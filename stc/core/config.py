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
class ChatConfig:
    """The conversational model. See docs/CHATBOT.md.

    A separate section from `intelligence` because it is a separate model with
    a separate job, and folding them together is exactly the mistake that
    makes "which one is loaded?" unanswerable. Nothing here is shared with
    intent parsing except the machine it runs on.
    """

    enabled: bool = True
    model_id: str = "qwen3-1.7b-q4_k_m-chat"
    """Titan Fast by default -- see `intelligence.model_registry.TITAN_PERSONAS`
    and `DEFAULT_PERSONA`. A literal id rather than an import of that module:
    `core` sits below `intelligence` in the layering and may not import it."""

    context_tokens: int = 2048
    """Clamped by `core.limits.clamp_chat_context`, which is the only path to
    a runtime. 2048 is the ceiling as well as the default."""

    max_output_tokens: int = 320
    """A conversational reply, not an essay. Long enough for a paragraph and a
    short list; short enough that a wandering answer is cut rather than paid
    for in full on a two-core machine."""

    temperature: float = 0.6
    """Higher than intent parsing's 0.2 on purpose: a conversation that always
    produces the same sentence for the same question reads as a lookup table.
    Still well below 1.0, because a local 1.5B model at high temperature
    invents facts about the application it is describing."""

    threads: int = 0
    history_turns: int = 6
    """Exchanges kept in the prompt. The conversation is held in memory by the
    chat service and is bounded here rather than by the window running out:
    truncation the application controls is truncation it can explain."""

    thinking: bool = False
    """The conversational model is a reasoning distillation and emits a
    `<think>` block by default. STC strips it and asks the model not to
    produce one, because on this hardware the reasoning tokens cost more than
    the answer and the user never sees them."""

    idle_unload_seconds: int = 240
    """Shorter than intent parsing's 300. A chat model is loaded while someone
    is talking to it; once they stop, the memory is better spent elsewhere."""

    min_context_tokens: int = 1024
    """The floor a conversational load may fall back to under pressure.

    Half the ceiling here, unlike intent parsing where floor and ceiling are
    equal. The reason is the KV cache: at 29 MB per 1K tokens, halving this
    model's window genuinely saves 30 MB, where halving the intent model's
    saved 3% of a much larger figure. A shorter conversation still answers;
    a truncated action catalogue does not."""

    required_free_ram_mb: int = 2000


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

    # --- STC's own footprint -------------------------------------------------
    # The thresholds above describe the *machine*; these describe STC. Both
    # matter and they fail differently: a machine can be short of memory while
    # STC is tiny, and STC can be bloated on a machine with gigabytes spare.
    # Measured baseline is ~2.06 GB peak with the model loaded, so the warning
    # line sits just above a healthy loaded state rather than inside it.

    process_warning_mb: int = 2560
    """2.5 GB. Above this STC starts giving up caches."""

    process_critical_mb: int = 2867
    """2.8 GB. Above this the model is released as soon as it is idle."""

    process_hard_limit_mb: int = 3072
    """3.0 GB. STC never *intentionally* allocates past this: a load that
    would project beyond it is refused rather than attempted."""

    # --- dual-model admission ------------------------------------------------
    # Two resident models is the exception, and every one of these has to hold
    # at the moment of the second load. They are thresholds rather than a
    # single "high-end" flag because each one fails differently: too little
    # memory swaps, too few cores makes both models slow, and an unusable GPU
    # means the second model lands on the same cores as the first.

    dual_model_enabled: bool = True
    """Whether dual-model mode may *ever* be entered. Setting this false pins
    STC to one model regardless of hardware, which is the supported way to
    turn the exception off."""

    dual_model_min_available_ram_mb: int = 10240
    """10 GB *available* — not installed. A 16 GB machine with 11 GB in use
    has no more room than an 8 GB one."""

    dual_model_min_logical_cores: int = 6
    dual_model_min_vram_mb: int = 4096
    dual_model_requires_gpu: bool = True
    """A suitable GPU is required, and "suitable" includes the model runtime
    being able to address it — see `runtime.hardware.GpuInfo.suitable`. On a
    stock CPU-only install this is false and dual-model mode is unreachable,
    which is the correct outcome rather than a limitation."""



@dataclass(slots=True)
class ResearchConfig:
    """Web Search and Deep Search. See docs/RESEARCH_SEARCH.md.

    Every field is a bound. The subsystem opens a real browser and reads real
    pages, so the difference between "bounded" and "sensible defaults" is the
    difference between a search that costs 300 MB for twelve seconds and one
    that quietly keeps twenty tabs open on a two-core laptop.

    Sizes are for the baseline machine: an i5-6300U with 12 GB. Three
    concurrent page loads is where a fourth stops making a deep search faster,
    and the page budgets are what keep peak memory during a search inside the
    same envelope as a model load.
    """

    enabled: bool = True

    provider_order: str = "brave,startpage,bing,duckduckgo,searxng,google,mojeek"
    """Comma-separated, tried in order, first usable answer wins. A preference
    rather than a ranking of quality — see `research/providers.py`."""

    searx_instance: str = "https://search.inetol.net"
    """The SearXNG instance used by the `searxng` provider. Configurable
    because a public instance is somebody else's machine and may move."""

    deep_sources: str = "reddit,stackoverflow,github,wikipedia,superuser"

    web_max_pages: int = 4
    deep_max_pages: int = 10
    web_page_concurrency: int = 2
    deep_page_concurrency: int = 3
    web_budget_seconds: int = 60
    deep_budget_seconds: int = 150
    web_max_results: int = 12
    deep_max_results: int = 28
    per_source_results: int = 6

    navigation_timeout_ms: int = 15000
    idle_timeout_ms: int = 4000
    max_html_chars: int = 900000
    web_extract_chars: int = 10000
    deep_extract_chars: int = 16000

    cache_ttl_seconds: int = 1800
    cache_page_ttl_seconds: int = 3600
    cache_max_entries: int = 240
    cache_max_disk_bytes: int = 2097152
    cache_persist: bool = True

    browser_idle_seconds: int = 120
    """How long an idle guest browser is kept before it is closed. Keeping it
    saves about a second on the next search; keeping it for ever is a
    Chromium process the user never asked for."""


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
    chat: ChatConfig = field(default_factory=ChatConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    resources: ResourceConfig = field(default_factory=ResourceConfig)
    research: ResearchConfig = field(default_factory=ResearchConfig)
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
