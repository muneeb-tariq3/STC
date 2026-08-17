"""Resource policy — turns measurements into decisions.

The policy answers three questions for the model layer:

* May the model load at all right now?
* How much context may it use?
* Should a loaded model be released?

Degradation is graceful and staged. Under pressure STC first shrinks context,
then refuses new loads, then unloads. It never lets the machine start swapping,
because on a mechanical disk or a modest SSD that is indistinguishable from a
hang.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from stc.core.config import IntelligenceConfig, ResourceConfig
from stc.core.logging_setup import get_logger
from stc.runtime.monitor import ResourceMonitor, ResourceSnapshot

_log = get_logger("runtime.policy")

REDUCED_CONTEXT_RATIO = 0.85
"""What a minimum-context load costs relative to a full-context one.

Measured on Qwen3-4B Q4_K_M: 4519 MB at 2048 tokens against 5387 MB at 8192,
which is 0.84. Rounded up, because being wrong in this direction means swapping.
"""


class ResourceMode(str, Enum):
    """The machine's current headroom."""

    NORMAL = "normal"
    """Everything is permitted at full context."""

    DEGRADED = "degraded"
    """Context is reduced; a loaded model stays, new loads are discouraged."""

    CRITICAL = "critical"
    """Model must be unloaded and new loads refused. STC stays usable — the
    deterministic resolver needs no model at all."""

    UNKNOWN = "unknown"
    """Measurement unavailable (no psutil). Treated conservatively."""


@dataclass(frozen=True, slots=True)
class LoadDecision:
    allowed: bool
    context_tokens: int
    reason: str


class ResourcePolicy:
    def __init__(
        self,
        monitor: ResourceMonitor,
        resource_config: ResourceConfig,
        intelligence_config: IntelligenceConfig,
    ) -> None:
        self._monitor = monitor
        self._config = resource_config
        self._ai = intelligence_config
        self._mode = ResourceMode.NORMAL

    @property
    def mode(self) -> ResourceMode:
        return self._mode

    def evaluate(self, force: bool = False) -> ResourceMode:
        """Recompute the mode from a fresh sample."""
        snapshot = self._monitor.sample(force=force)
        previous = self._mode
        self._mode = self._classify(snapshot)

        if self._mode is not previous:
            _log.info(
                "Resource mode %s -> %s (%d MB free, CPU %.0f%%)",
                previous.value, self._mode.value,
                snapshot.available_ram_mb, snapshot.cpu_percent,
            )
        return self._mode

    def _classify(self, snapshot: ResourceSnapshot) -> ResourceMode:
        if not snapshot.valid:
            return ResourceMode.UNKNOWN
        if snapshot.available_ram_mb <= self._config.ram_critical_mb:
            return ResourceMode.CRITICAL
        if (
            snapshot.available_ram_mb <= self._config.ram_pressure_mb
            or snapshot.cpu_percent >= self._config.cpu_pressure_percent
        ):
            return ResourceMode.DEGRADED
        return ResourceMode.NORMAL

    # --- decisions -----------------------------------------------------------

    def may_load_model(self) -> LoadDecision:
        """Decide whether loading the SLM is safe right now."""
        snapshot = self._monitor.sample(force=True)
        mode = self.evaluate()

        if mode is ResourceMode.CRITICAL:
            return LoadDecision(
                False, 0, "This machine is low on memory right now."
            )

        if mode is ResourceMode.UNKNOWN:
            # Without measurement, allow but at reduced context.
            return LoadDecision(
                True, self._ai.min_context_tokens,
                "Memory can't be measured; using a small context.",
            )

        headroom = snapshot.available_ram_mb
        if headroom < self._ai.required_free_ram_mb:
            # Not enough for the full context, but perhaps enough for a small
            # one — the KV cache is what scales with context, not the weights.
            #
            # The ratio is measured rather than chosen: a 2048-token load peaks
            # at 4519 MB against 5387 MB for 8192, i.e. 84% of the full
            # requirement. A looser threshold would admit loads that then need
            # more memory than was checked for.
            if headroom >= self._ai.required_free_ram_mb * REDUCED_CONTEXT_RATIO:
                return LoadDecision(
                    True, self._ai.min_context_tokens,
                    "Loading with a reduced context to save memory.",
                )
            return LoadDecision(
                False, 0,
                f"I need about {self._ai.required_free_ram_mb} MB free and there's "
                f"{headroom} MB.",
            )

        context = self._ai.context_tokens
        if mode is ResourceMode.DEGRADED:
            context = max(self._ai.min_context_tokens, context // 2)
            return LoadDecision(True, context, "Loading with a reduced context.")

        return LoadDecision(True, context, "")

    def should_unload(self) -> bool:
        """True when a loaded model must be released immediately."""
        return self.evaluate() is ResourceMode.CRITICAL

    def effective_context(self, requested: int) -> int:
        """Clamp a requested context to what the current mode allows."""
        ceiling = {
            ResourceMode.NORMAL: self._ai.context_tokens,
            ResourceMode.DEGRADED: max(self._ai.min_context_tokens, self._ai.context_tokens // 2),
            ResourceMode.CRITICAL: 0,
            ResourceMode.UNKNOWN: self._ai.min_context_tokens,
        }[self._mode]
        return max(0, min(requested, ceiling))

    def recommended_threads(self) -> int:
        """Inference thread count for the current machine and mode.

        Under pressure the model gets a single thread so the rest of the
        system keeps responding, even if that makes inference slower.
        """
        if self._mode is ResourceMode.DEGRADED:
            return 1
        return self._monitor.recommended_threads()

    def snapshot(self) -> dict[str, object]:
        """Current state for the Settings page and diagnostics."""
        sample = self._monitor.sample()
        return {**sample.to_dict(), "mode": self._mode.value}
