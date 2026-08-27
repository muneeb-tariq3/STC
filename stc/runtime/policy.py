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
from typing import Any

from stc.core.config import IntelligenceConfig, ResourceConfig
from stc.core.limits import clamp_context
from stc.core.logging_setup import get_logger
from stc.runtime.monitor import ResourceMonitor, ResourceSnapshot

_log = get_logger("runtime.policy")

REDUCED_CONTEXT_RATIO = 0.97
"""What a minimum-context load costs relative to a full-context one.

Re-measured for Qwen3-1.7B Q4_K_M: 1945 MB at 512 tokens against 2003 MB at
1024, which is 0.971.

**That number is the reason context is no longer the lever this policy pulls
first.** Halving the window saves 58 MB — under 3% — because at 1024 tokens
the KV cache is a rounding error next to the weights and the compute buffers,
and the measured cost of the smaller window is a visibly worse answer (the
lean prompt drops the optional-entity lists). So `min_context_tokens` now
equals the ceiling, and the staged degradation is: single-thread inference,
then refuse new loads, then unload. Shrinking context to save 3% while making
every answer worse is not a trade worth having.

The ratio stays because the gate still uses it: at 97% of the requirement a
load is admitted with tighter headroom rather than refused outright."""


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
class ModelDemand:
    """What one model needs, as the policy has to weigh it.

    A three-field view rather than the config object itself, so the policy
    stays usable by both model roles without importing either one's settings
    class. `from_config` accepts anything carrying these names, which is what
    both `IntelligenceConfig` and `ChatConfig` do.
    """

    context_tokens: int
    min_context_tokens: int
    required_free_ram_mb: int

    @classmethod
    def from_config(cls, config: Any) -> ModelDemand:
        return cls(
            context_tokens=int(config.context_tokens),
            min_context_tokens=int(config.min_context_tokens),
            required_free_ram_mb=int(config.required_free_ram_mb),
        )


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

    def may_load_model(self, wants: ModelDemand | None = None) -> LoadDecision:
        """Decide whether loading a model is safe right now.

        `wants` describes the model asking. It defaults to the intent model,
        which is the only caller that existed when this method was written;
        the conversational model passes its own numbers because they are
        genuinely different — a bigger window over a cheaper KV cache — and
        deciding for one model using another's requirements would be
        arithmetic on the wrong figures.
        """
        demand = wants or ModelDemand.from_config(self._ai)
        snapshot = self._monitor.sample(force=True)
        mode = self.evaluate()

        if mode is ResourceMode.CRITICAL:
            return LoadDecision(
                False, 0, "This machine is low on memory right now."
            )

        if mode is ResourceMode.UNKNOWN:
            # Without measurement, allow but at reduced context.
            return LoadDecision(
                True, demand.min_context_tokens,
                "Memory can't be measured; using a small context.",
            )

        headroom = snapshot.available_ram_mb
        if headroom < demand.required_free_ram_mb:
            # Not enough for the full context, but perhaps enough for a small
            # one — the KV cache is what scales with context, not the weights.
            #
            # The ratio is measured rather than chosen: a 2048-token load peaks
            # at 4519 MB against 5387 MB for 8192, i.e. 84% of the full
            # requirement. A looser threshold would admit loads that then need
            # more memory than was checked for.
            if headroom >= demand.required_free_ram_mb * REDUCED_CONTEXT_RATIO:
                return LoadDecision(
                    True, demand.min_context_tokens,
                    "Loading with a reduced context to save memory.",
                )
            return LoadDecision(
                False, 0,
                f"I need about {demand.required_free_ram_mb} MB free and there's "
                f"{headroom} MB.",
            )

        context = demand.context_tokens
        if mode is ResourceMode.DEGRADED:
            context = max(demand.min_context_tokens, context // 2)
            return LoadDecision(True, context, "Loading with a reduced context.")

        return LoadDecision(True, context, "")

    def should_unload(self) -> bool:
        """True when a loaded model must be released immediately."""
        return self.evaluate() is ResourceMode.CRITICAL

    def effective_context(self, requested: int) -> int:
        """Clamp a requested context to what the current mode allows.

        The product ceiling applies on top of the mode's: a policy that felt
        generous still cannot hand out more than
        `context_budget.MAX_CONTEXT_TOKENS`.
        """
        ceiling = {
            ResourceMode.NORMAL: self._ai.context_tokens,
            ResourceMode.DEGRADED: max(self._ai.min_context_tokens, self._ai.context_tokens // 2),
            ResourceMode.CRITICAL: 0,
            ResourceMode.UNKNOWN: self._ai.min_context_tokens,
        }[self._mode]
        allowed = max(0, min(requested, ceiling))
        return clamp_context(allowed) if allowed else 0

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
