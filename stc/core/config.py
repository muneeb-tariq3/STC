"""Typed application configuration.

Configuration resolves from three sources, later sources winning:

1. Dataclass defaults in this module (always valid, always complete).
2. ``<data>/config/settings.json`` — the user-writable profile.
3. ``STC_*`` environment variables — for development and testing overrides.

Persisted *user preferences* (theme choice, voice on/off, …) live in the
``settings`` SQLite table via :class:`stc.services.settings_service`, not here.
This module owns *machine/runtime* configuration that must be readable before
the database exists.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from typing import Any

from stc.core.errors import ConfigError
from stc.core.paths import AppPaths, app_paths

_ENV_PREFIX = "STC_"


@dataclass(slots=True)
class LoggingConfig:
    level: str = "INFO"
    console: bool = True
    file: bool = True
    max_bytes: int = 2 * 1024 * 1024
    backup_count: int = 5


@dataclass(slots=True)
class DatabaseConfig:
    journal_mode: str = "WAL"
    synchronous: str = "NORMAL"
    busy_timeout_ms: int = 5000
    foreign_keys: bool = True


@dataclass(slots=True)
class IntelligenceConfig:
    """Local SLM runtime settings. See docs/AI_QWEN.md."""

    enabled: bool = True
    model_id: str = "qwen3-1.7b-q4_k_m"
    context_tokens: int = 1024
    """The context window. **1024 is the ceiling, not merely the default** —
    `intelligence.context_budget.clamp_context` is the only path by which any
    number here reaches llama.cpp, and it cannot be raised from a settings
    file or an environment variable. The KV cache is the one allocation that
    scales without bound, and parsing one sentence into one small JSON object
    has no honest use for more."""

    min_context_tokens: int = 1024
    """The floor a load may fall back to under memory pressure — equal to the
    ceiling, deliberately.

    Measured: halving the window to 512 saves 58 MB of 2003 and costs real
    accuracy, because the prompt has to drop to its lean rendering to fit. STC
    would rather refuse a load than serve a worse answer for 3% of the
    footprint. See `runtime.policy.REDUCED_CONTEXT_RATIO`.

    The lean prompt variants are kept regardless: the catalogue grows every
    time an action is added, and `context_budget.fit` degrading gracefully is
    what stops that growth from silently truncating the prompt one day."""

    max_output_tokens: int = 192
    """Intent JSON is ~40 tokens; a hard cap prevents runaway generation.
    Reduced from 256 because at a 1024-token window every token reserved for
    the answer is a token the action catalogue cannot use."""

    temperature: float = 0.2
    threads: int = 0
    """0 means: choose at runtime from physical core count."""

    thinking: bool = False
    """Reasoning traces are off for routine commands.

    Qwen3-1.7B is a *hybrid* model, so this is enforced rather than assumed:
    `prompts.THINKING_SUPPRESSION` prefixes each call with `/no_think`. Left
    on, the model would spend most of a 1024-token window deliberating about a
    sentence that needs no deliberation."""

    idle_unload_seconds: int = 300
    """Unload model weights after this much inactivity."""

    load_timeout_seconds: int = 120
    required_free_ram_mb: int = 2100
    """Refuse a full-context load if less than this is available; degrade
    instead.

    Measured, not guessed: a real 1024-token load of Qwen3-1.7B Q4_K_M peaks
    at ~1.9 GB resident (see `ModelDescriptor.ram_estimate_mb` and
    docs/AI_QWEN.md §9), and the headroom above that is what stops the machine
    reaching the gate and the swap file at the same moment. The 5400 that
    stood here was measured for Qwen3-4B at 8K and would now refuse a load on
    a machine with twice the memory the model actually needs."""


@dataclass(slots=True)
class VoiceConfig:
    """Offline speech settings. See docs/VOICE.md."""

    enabled: bool = False
    engine: str = "vosk"
    model_id: str = "vosk-model-small-en-us-0.15"
    sample_rate: int = 16000
    wake_word: str = "titan"
    wake_word_enabled: bool = True
    push_to_talk_hotkey: str = "Ctrl+Alt+Space"
    tts_enabled: bool = True
    tts_rate: int = 180


@dataclass(slots=True)
class ResourceConfig:
    """Adaptive resource management thresholds. See docs/RESOURCE_MANAGEMENT.md."""

    sample_interval_seconds: int = 10
    """Monitoring is polled and slow on purpose — no tight timers."""

    ram_pressure_mb: int = 1200
    """Free system RAM below this puts STC into DEGRADED mode."""

    ram_critical_mb: int = 600
    """Below this, the model is unloaded immediately (CRITICAL mode)."""

    cpu_pressure_percent: float = 85.0
    max_concurrent_inferences: int = 1


@dataclass(slots=True)
class WindowsConfig:
    """Windows integration policy. See docs/WINDOWS_INTEGRATION.md."""

    allow_application_launch: bool = True
    allow_application_close: bool = True
    allow_file_open: bool = True
    allow_url_open: bool = True
    default_search_engine: str = "duckduckgo"
    app_index_refresh_hours: int = 24


@dataclass(slots=True)
class UiConfig:
    theme: str = "light"
    window_width: int = 1440
    window_height: int = 900
    min_window_width: int = 1024
    min_window_height: int = 640
    reduced_motion: bool = False
    """Set automatically on low-end hardware; disables non-essential animation."""


def _default_environment() -> str:
    """A packaged build is production unless told otherwise.

    The distinction is not cosmetic: it is what the log header states, and it
    is the switch a support question ("what does the log say at the top?")
    turns on. Defaulting a shipped binary to "development" makes every install
    look like someone's work in progress.
    """
    from stc.core.paths import is_frozen

    return "production" if is_frozen() else "development"


@dataclass(slots=True)
class AppConfig:
    environment: str = field(default_factory=_default_environment)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    intelligence: IntelligenceConfig = field(default_factory=IntelligenceConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    resources: ResourceConfig = field(default_factory=ResourceConfig)
    windows: WindowsConfig = field(default_factory=WindowsConfig)
    ui: UiConfig = field(default_factory=UiConfig)

    paths: AppPaths | None = None
    """Populated by :func:`load_config`; excluded from serialisation."""

    def to_dict(self) -> dict[str, Any]:
        data = {f.name: getattr(self, f.name) for f in fields(self) if f.name != "paths"}
        return {k: (asdict(v) if is_dataclass(v) else v) for k, v in data.items()}


def _apply_mapping(section: Any, values: dict[str, Any], where: str) -> None:
    """Overlay a dict onto a dataclass instance, rejecting unknown keys."""
    known = {f.name: f.type for f in fields(section)}
    for key, value in values.items():
        if key not in known:
            raise ConfigError(
                "Your settings file has an unrecognised option.",
                detail=f"{where}.{key} is not a known setting",
            )
        setattr(section, key, value)


def _coerce(raw: str, current: Any) -> Any:
    if isinstance(current, bool):
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(current, int):
        return int(raw)
    if isinstance(current, float):
        return float(raw)
    return raw


def _apply_environment(config: AppConfig) -> None:
    """Overlay ``STC_<SECTION>_<FIELD>`` variables, e.g. ``STC_LOGGING_LEVEL=DEBUG``."""
    sections = {f.name.upper(): getattr(config, f.name) for f in fields(config)
                if f.name != "paths" and is_dataclass(getattr(config, f.name))}
    for env_key, raw in os.environ.items():
        if not env_key.startswith(_ENV_PREFIX):
            continue
        remainder = env_key[len(_ENV_PREFIX):]
        for section_name, section in sections.items():
            prefix = section_name + "_"
            if not remainder.startswith(prefix):
                continue
            field_name = remainder[len(prefix):].lower()
            if any(f.name == field_name for f in fields(section)):
                setattr(section, field_name, _coerce(raw, getattr(section, field_name)))
            break
        else:
            if remainder == "ENVIRONMENT":
                config.environment = raw


def load_config() -> AppConfig:
    """Build the effective configuration for this process."""
    paths = app_paths()
    config = AppConfig(paths=paths)

    settings_file = paths.user_config_file
    if settings_file.exists():
        try:
            payload = json.loads(settings_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(
                "Your settings file is damaged, so defaults were used.",
                detail=f"{settings_file}: {exc}",
            ) from exc
        for key, value in payload.items():
            if key == "environment":
                config.environment = value
            elif isinstance(value, dict) and hasattr(config, key):
                _apply_mapping(getattr(config, key), value, key)

    _apply_environment(config)
    return config


def save_config(config: AppConfig) -> None:
    """Persist the machine/runtime configuration back to disk."""
    target = config.paths.user_config_file if config.paths else app_paths().user_config_file
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(config.to_dict(), indent=2), encoding="utf-8")
