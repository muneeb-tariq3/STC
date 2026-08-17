"""Intent validation — the gate every command passes through.

Nothing reaches a handler without being approved here. The validator is the one
place that enforces:

* the action exists in the closed vocabulary (`UNKNOWN` is always rejected);
* the local model may only originate actions marked `model_allowed`;
* model-sourced intents clear a confidence floor;
* unknown entity keys are dropped, not passed through;
* entities in `UI_ONLY_ENTITIES` survive only on a UI-issued intent;
* entity values are coerced to the types handlers expect;
* required entities are present, or the command asks for what's missing;
* external targets are shaped safely (no shell metacharacters, no unsupported
  URL schemes, no UNC or system paths).

Path and target *resolution* — turning "chrome" into an executable — is the
Windows layer's job. The validator only decides whether the request is
well-formed and permitted.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from stc.commands.intent import Intent, ValidatedIntent
from stc.commands.vocabulary import MODEL_ALLOWED, Action, RiskLevel, spec_for
from stc.core.errors import MissingEntityError, UnsafeCommandError
from stc.core.logging_setup import get_logger
from stc.models.command import CommandSource

_log = get_logger("commands.validator")

MODEL_CONFIDENCE_FLOOR = 0.45
"""Below this, a model intent is treated as "didn't understand" rather than
acted on. Asking again costs a second; acting on a coin-flip costs trust."""

# Characters that would let a target smuggle a second command into a shell.
# STC never invokes a shell, but defence in depth is cheap here.
_SHELL_METACHARACTERS = re.compile(r"[;&|`$<>\n\r\x00]")

_ALLOWED_URL_SCHEMES = frozenset({"http", "https"})

_URL_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")
"""Matches a URI scheme prefix per RFC 3986, with or without an authority."""

# Paths STC refuses to open regardless of who asked.
_FORBIDDEN_PATH_FRAGMENTS = (
    r"\windows\system32",
    r"\windows\syswow64",
    r"\system volume information",
    r"\$recycle.bin",
)

_VALID_PRIORITIES = frozenset({"low", "normal", "high", "urgent"})
_VALID_OPERATION_STATUSES = frozenset({"planned", "pending", "completed", "cancelled"})
_VALID_RESOURCE_KINDS = frozenset({"file", "folder", "url", "application", "note_link"})

# Entity names that reference a stored row: an integer id from the UI, or a
# name/title the service resolves. Grouped so a new entity type gets the same
# treatment automatically.
_REFERENCE_ENTITIES = frozenset({
    "task", "project", "note", "event", "resource", "operation",
})
_VALID_TASK_STATUSES = frozenset({"todo", "in_progress", "blocked", "done", "cancelled"})
_VALID_PROJECT_STATUSES = frozenset({"active", "on_hold", "completed", "archived"})

UI_ONLY_ENTITIES = frozenset({"pid"})
"""Entities that only a real UI call site may supply.

The same reasoning as `confirmed`: these name a *machine* fact the user picked
off a list they were looking at, not a fact anyone can mean in a sentence. A
process id is the clearest case — the Applications page knows which of three
Chrome windows the user clicked, and a model asked to close Chrome would be
guessing a number. Declared on the spec so the page can send it, dropped here
for every other source so nothing else can.
"""

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

MAX_TEXT_LENGTH = 500
MAX_BODY_LENGTH = 20_000


class IntentValidator:
    """Turns an :class:`Intent` into a :class:`ValidatedIntent`, or refuses."""

    def validate(self, intent: Intent, *, confirmed: bool = False) -> ValidatedIntent:
        """Approve `intent` or raise.

        `confirmed` comes from the UI confirmation dialog and is passed as an
        argument rather than read from entities, so it cannot be forged by the
        interpretation layer.

        Raises:
            UnsafeCommandError: the action is unknown, forbidden for this
                source, below the confidence floor, or carries an unsafe target.
            MissingEntityError: required entities are absent.
        """
        action = intent.action

        # 1. Closed vocabulary.
        if action is Action.UNKNOWN:
            raise UnsafeCommandError("I didn't catch a command in that.")
        try:
            spec = spec_for(action)
        except KeyError as exc:
            _log.warning("Rejected unspecced action %r", action)
            raise UnsafeCommandError(detail=f"no spec for {action!r}") from exc

        # 2. Source permissions — the model cannot originate everything.
        if intent.source is CommandSource.MODEL:
            if action not in MODEL_ALLOWED:
                _log.warning("Model attempted a forbidden action: %s", action.value)
                raise UnsafeCommandError(
                    "I can't change that from a voice command.",
                    detail=f"{action.value} is not model_allowed",
                )
            if intent.confidence < MODEL_CONFIDENCE_FLOOR:
                raise UnsafeCommandError(
                    "I'm not sure what you meant there.",
                    detail=f"confidence {intent.confidence:.2f} below floor",
                )

        # 3. Prune unknown keys, then coerce what remains.
        allowed = spec.known_entities
        if intent.source is not CommandSource.UI:
            allowed = allowed - UI_ONLY_ENTITIES
        pruned = {k: v for k, v in intent.entities.items() if k in allowed}
        if dropped := set(intent.entities) - allowed:
            _log.debug("Dropped unknown entities for %s: %s", action.value, sorted(dropped))

        entities = {
            key: self._coerce(key, value)
            for key, value in pruned.items()
            if value not in (None, "")
        }
        entities = {k: v for k, v in entities.items() if v not in (None, "")}

        # 4. Required entities.
        missing = [name for name in spec.required if name not in entities]
        if missing:
            raise MissingEntityError(missing)

        # 5. Target safety for anything leaving the application.
        if spec.risk is RiskLevel.EXTERNAL:
            self._check_external(action, entities)

        return ValidatedIntent(
            action=action,
            entities=entities,
            source=intent.source,
            raw_input=intent.raw_input,
            normalized=intent.normalized,
            input_mode=intent.input_mode,
            requires_confirmation=spec.confirm,
            confirmed=confirmed,
        )

    # --- coercion ------------------------------------------------------------

    def _coerce(self, key: str, value: Any) -> Any:
        """Normalise an entity value to the type handlers expect.

        Returns ``None`` for values that cannot be made valid; step 4 then
        reports them as missing rather than letting a handler receive garbage.
        """
        if key in ("title", "name", "query", "target", "setting", "scope", "notes"):
            return self._clean_text(value, MAX_TEXT_LENGTH)

        if key == "body":
            return self._clean_text(value, MAX_BODY_LENGTH)

        if key == "description":
            return self._clean_text(value, MAX_BODY_LENGTH)

        if key == "date":
            text = self._clean_text(value, 32)
            return text if text and _DATE.match(text) else None

        if key == "time":
            text = self._clean_text(value, 16)
            return text if text and _TIME.match(text) else None

        if key == "priority":
            text = self._clean_text(value, 16)
            return text.lower() if text and text.lower() in _VALID_PRIORITIES else None

        if key == "status":
            text = self._clean_text(value, 24)
            if not text:
                return None
            lowered = text.lower().replace(" ", "_")
            valid = (_VALID_TASK_STATUSES | _VALID_PROJECT_STATUSES
                     | _VALID_OPERATION_STATUSES)
            return lowered if lowered in valid else None

        if key == "kind":
            text = self._clean_text(value, 24)
            if not text:
                return None
            lowered = text.lower().replace(" ", "_")
            return lowered if lowered in _VALID_RESOURCE_KINDS else None

        if key == "amount":
            # Accept "1,200.50" and "$1200" as typed; the service converts to
            # exact minor units.
            if isinstance(value, (int, float)):
                return float(value)
            text = self._clean_text(value, 32)
            if not text:
                return None
            cleaned = re.sub(r"[^0-9.-]", "", text)
            try:
                return float(cleaned)
            except ValueError:
                return None

        if key == "currency":
            text = self._clean_text(value, 8)
            return text.upper() if text else None

        if key == "reminder":
            text = self._clean_text(value, 32)
            return text if text and (_DATE.match(text) or _TIME.match(text)) else None

        if key == "pinned":
            # A flag, not text: QML sends a real bool, a spoken command would
            # arrive as a word. Anything unrecognised becomes None and is
            # dropped, so an ambiguous value never silently unpins something.
            if isinstance(value, bool):
                return value
            text = self._clean_text(value, 8)
            if text is None:
                return None
            lowered = text.lower()
            if lowered in ("1", "true", "yes", "on"):
                return True
            return False if lowered in ("0", "false", "no", "off") else None

        if key == "duration":
            try:
                minutes = int(value)
            except (TypeError, ValueError):
                return None
            return minutes if 1 <= minutes <= 24 * 60 else None

        if key == "pid":
            # A positive integer or nothing. Dropping a malformed value rather
            # than passing it on means the handler falls back to matching by
            # name, which is the safe behaviour, not a silent no-op.
            if isinstance(value, bool):
                return None
            try:
                pid = int(value)
            except (TypeError, ValueError):
                return None
            return pid if pid > 0 else None

        if key in _REFERENCE_ENTITIES:
            # An id or a name; the service resolves either against the database.
            if isinstance(value, bool):
                return None
            if isinstance(value, int):
                return value
            text = self._clean_text(value, MAX_TEXT_LENGTH)
            # A numeric string from QML is an id, not a title.
            if text and text.lstrip("-").isdigit():
                return int(text)
            return text

        if key == "value":
            # CHANGE_SETTING values stay as-is; that action is UI-only and its
            # handler validates against the settings registry.
            return value

        return self._clean_text(value, MAX_TEXT_LENGTH)

    @staticmethod
    def _clean_text(value: Any, limit: int) -> str | None:
        if value is None:
            return None
        text = str(value).replace("\x00", "").strip()
        if not text:
            return None
        return text[:limit]

    # --- external target safety ----------------------------------------------

    def _check_external(self, action: Action, entities: dict[str, Any]) -> None:
        if action is Action.OPEN_URL:
            self._check_url(str(entities.get("target", "")))
            return

        if action is Action.WEB_SEARCH:
            # A search *term* is exempt from the shell-metacharacter screen for
            # the same reason a URL's query string is, and more strongly: the
            # term is never interpolated anywhere. `launcher.web_search` runs
            # it through `quote_plus` before it becomes part of a URL, so `&`,
            # `|`, `$`, `<` and backticks all leave as percent-escapes. The
            # screen was rejecting ordinary English — "cats & dogs",
            # "a < b", "c++ <algorithm>" — for a threat that the encoding step
            # had already removed.
            #
            # Control characters are still refused. They cannot survive into a
            # URL, they are never what someone typed on purpose, and a newline
            # is the one character that could split a log line or a header.
            query = str(entities.get("query", ""))
            if any(ord(character) < 0x20 or ord(character) == 0x7F for character in query):
                raise UnsafeCommandError(
                    "That search contains characters I can't send.",
                    detail="control character in query",
                )
            return

        target = str(entities.get("target", ""))
        if _SHELL_METACHARACTERS.search(target):
            raise UnsafeCommandError(
                "That target isn't something I can open.",
                detail=f"shell metacharacter in target for {action.value}",
            )

        if action in (Action.OPEN_FILE, Action.OPEN_FOLDER):
            self._check_path(target)

    @staticmethod
    def _check_url(raw: str) -> None:
        # URLs are exempt from the shell-metacharacter screen that other
        # targets get, because `&` and `$` are ordinary in a query string and
        # rejecting them would break real addresses. They are *not* exempt from
        # a screen entirely: a well-formed URL contains no whitespace and no
        # control characters, so anything carrying them is either malformed or
        # an attempt to smuggle a second instruction past the reader's eye
        # ("http://example.com; shutdown -s").
        if any(character.isspace() or ord(character) < 0x20 for character in raw):
            raise UnsafeCommandError(
                "That doesn't look like a web address.",
                detail="whitespace or control character in URL",
            )

        # Detect *any* scheme, not just "://". Schemes like `javascript:` and
        # `file:` have no authority component, so testing for "://" would let
        # them through and then prepend "https://", producing a URL that looks
        # valid but carries the original payload in its host.
        candidate = raw if _URL_SCHEME.match(raw) else f"https://{raw}"
        parsed = urlparse(candidate)
        if parsed.scheme.lower() not in _ALLOWED_URL_SCHEMES:
            raise UnsafeCommandError(
                "I can only open web addresses.",
                detail=f"blocked URL scheme: {parsed.scheme!r}",
            )
        if not parsed.netloc:
            raise UnsafeCommandError(
                "That doesn't look like a web address.", detail=f"no host in {raw!r}"
            )

    @staticmethod
    def _check_path(raw: str) -> None:
        lowered = raw.lower()
        if lowered.startswith("\\\\"):
            raise UnsafeCommandError(
                "I can't open network paths.", detail="UNC path rejected"
            )
        for fragment in _FORBIDDEN_PATH_FRAGMENTS:
            if fragment in lowered:
                raise UnsafeCommandError(
                    "That location is off limits.",
                    detail=f"forbidden path fragment: {fragment}",
                )
