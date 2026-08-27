"""User settings.

A *registry* of known settings sits in front of the key/value table. A setting
that is not registered cannot be written, which is what makes CHANGE_SETTING
safe to expose to the command pipeline at all: the set of reachable keys and
their permitted values is fixed in code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from stc.core.errors import ValidationError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory
from stc.repositories.settings_repository import SettingsRepository
from stc.services.activity_service import ActivityService

_log = get_logger("services.settings")


@dataclass(frozen=True, slots=True)
class SettingSpec:
    key: str
    default: Any
    description: str
    choices: tuple[Any, ...] | None = None
    minimum: float | None = None
    maximum: float | None = None
    user_visible: bool = True

    def validate(self, value: Any) -> Any:
        """Coerce and range-check a candidate value."""
        if isinstance(self.default, bool):
            if isinstance(value, str):
                value = value.strip().lower() in ("1", "true", "yes", "on", "enabled")
            value = bool(value)
        elif isinstance(self.default, int) and not isinstance(self.default, bool):
            try:
                value = int(value)
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    f"{self.description} needs a number.", field=self.key
                ) from exc
        elif isinstance(self.default, float):
            try:
                value = float(value)
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    f"{self.description} needs a number.", field=self.key
                ) from exc
        elif isinstance(self.default, str):
            value = str(value).strip()

        if self.choices is not None and value not in self.choices:
            allowed = ", ".join(str(c) for c in self.choices)
            raise ValidationError(
                f"{self.description} must be one of: {allowed}.", field=self.key
            )
        if self.minimum is not None and value < self.minimum:
            raise ValidationError(
                f"{self.description} can't be below {self.minimum}.", field=self.key
            )
        if self.maximum is not None and value > self.maximum:
            raise ValidationError(
                f"{self.description} can't be above {self.maximum}.", field=self.key
            )
        return value


# The complete set of writable settings. Adding a row here is the only way to
# make a new preference reachable from the UI or the command pipeline.
REGISTRY: dict[str, SettingSpec] = {
    s.key: s
    for s in (
        SettingSpec("ui.theme", "light", "Theme", choices=("light", "dark", "system")),
        SettingSpec("ui.reduced_motion", False, "Reduced motion"),
        SettingSpec("ui.sidebar_collapsed", False, "Collapsed sidebar"),
        SettingSpec("ui.start_page", "dashboard", "Start page"),
        SettingSpec("ui.density", "comfortable", "Density",
                    choices=("comfortable", "compact")),

        SettingSpec("voice.enabled", False, "Voice control"),
        SettingSpec("voice.wake_word_enabled", True, "Wake word"),
        SettingSpec("voice.tts_enabled", True, "Spoken replies"),

        SettingSpec("ai.enabled", True, "Local assistant"),
        SettingSpec("ai.idle_unload_seconds", 300, "Model idle timeout",
                    minimum=30, maximum=3600),

        # The chatbot has its own switch rather than riding on `ai.enabled`.
        # They are two models with two costs, and someone who wants commands
        # understood but no conversation partner should not have to give up
        # both to get one.
        SettingSpec("chat.enabled", True, "Titan"),

        SettingSpec("system.allow_app_launch", True, "Allow launching applications"),
        SettingSpec("system.allow_app_close", True, "Allow closing applications"),
        SettingSpec("system.search_engine", "duckduckgo", "Search engine",
                    choices=("duckduckgo", "google", "bing")),

        # Web research. Distinct from `system.search_engine` above, which
        # decides where the WEB_SEARCH command sends the *user's own* browser.
        # These describe STC's own reading of the web in its guest browser.
        SettingSpec("research.enabled", True, "Web and Deep Search"),
        SettingSpec("research.deep_max_pages", 10, "Pages read in a Deep Search",
                    minimum=2, maximum=20),
        SettingSpec("research.browser_idle_seconds", 120,
                    "Close the search browser after", minimum=30, maximum=900),

        SettingSpec("notifications.enabled", True, "Notifications"),
        SettingSpec("notifications.reminder_lead_minutes", 10, "Reminder lead time",
                    minimum=0, maximum=1440),

        SettingSpec("data.activity_retention_days", 180, "Activity retention",
                    minimum=7, maximum=3650),
        SettingSpec("data.autobackup_enabled", True, "Automatic backups"),

        SettingSpec("app.first_run_completed", False, "First run completed",
                    user_visible=False),
        SettingSpec("app.user_display_name", "", "Your name"),
    )
}


class SettingsService:
    def __init__(
        self,
        repository: SettingsRepository,
        events: EventBus,
        activity: ActivityService,
    ) -> None:
        self._repo = repository
        self._events = events
        self._activity = activity
        self._cache: dict[str, Any] | None = None

    # --- reads ---------------------------------------------------------------

    def get(self, key: str) -> Any:
        """Read a setting, falling back to its registered default."""
        spec = REGISTRY.get(key)
        if spec is None:
            raise ValidationError("That setting doesn't exist.", field=key)
        return self._all().get(key, spec.default)

    def all(self) -> dict[str, Any]:
        """Every registered setting with its effective value."""
        stored = self._all()
        return {key: stored.get(key, spec.default) for key, spec in REGISTRY.items()}

    def user_visible(self) -> dict[str, Any]:
        values = self.all()
        return {k: v for k, v in values.items() if REGISTRY[k].user_visible}

    def _all(self) -> dict[str, Any]:
        if self._cache is None:
            self._cache = self._repo.all()
        return self._cache

    # --- writes --------------------------------------------------------------

    def set(self, key: str, value: Any) -> Any:
        """Validate and persist one setting. Returns the stored value."""
        spec = REGISTRY.get(key)
        if spec is None:
            _log.warning("Rejected write to unregistered setting %r", key)
            raise ValidationError("That setting doesn't exist.", field=key)

        coerced = spec.validate(value)
        previous = self._all().get(key, spec.default)
        if coerced == previous:
            return coerced

        self._repo.set(key, coerced)
        self._cache = None

        self._events.publish(
            Event.SETTING_CHANGED, source="settings_service", key=key, value=coerced
        )
        self._activity.record(
            ActivityCategory.SYSTEM,
            "setting_changed",
            f"{spec.description} changed to {coerced}",
            entity_type="setting",
            metadata={"key": key, "from": previous, "to": coerced},
        )
        return coerced

    def reset(self, key: str) -> Any:
        spec = REGISTRY.get(key)
        if spec is None:
            raise ValidationError("That setting doesn't exist.", field=key)
        self._repo.remove(key)
        self._cache = None
        self._events.publish(
            Event.SETTING_CHANGED, source="settings_service", key=key, value=spec.default
        )
        return spec.default

    def ensure_defaults(self) -> None:
        """Materialise defaults for keys that have never been written.

        Keeps the settings table self-documenting: a user inspecting a backup
        sees the full configuration, not just what they happened to change.
        """
        stored = self._repo.all()
        missing = {k: s.default for k, s in REGISTRY.items() if k not in stored}
        if missing:
            self._repo.set_many(missing)
            self._cache = None
            _log.info("Initialised %d default settings", len(missing))
