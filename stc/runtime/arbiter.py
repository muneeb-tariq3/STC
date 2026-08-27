"""Model exclusivity.

STC has two models and normally no resident ones. This module owns the single
question that keeps that true: *may this role bring its model into memory right
now, and what has to go first?*

The rule, in the order it is applied:

1. **Nothing is loaded by opening a page.** Admission is only ever asked for by
   a request that genuinely needs inference. This module never initiates a
   load; it only answers.
2. **One model at a time.** If the other role is resident, it is released
   before the new one loads — released, not suspended, because a suspended
   llama.cpp context still holds its weights and its compute buffers.
3. **Except on verified high-end hardware**, where both may coexist. Every one
   of the conditions is measured at the moment of the second load, never
   inferred from a machine's spec sheet: available memory, logical cores, and
   a GPU the *installed runtime can actually address*.
4. **A request in flight is never interrupted.** If the other role's model is
   mid-generation, the new load is refused rather than the running one killed.
   The refusal is a sentence the user can act on, and the caller retries when
   the other request finishes.

Two boundaries, both deliberate:

* **This module cannot load anything.** It holds callbacks — unload, is-busy,
  is-loaded — registered by the model layer, and answers questions. It cannot
  reach `stc.intelligence`, by layering rule and by import.
* **It measures rather than assumes.** Every number it decides on comes from
  `ResourceMonitor` and `hardware.detect_gpu`, sampled at the moment of the
  decision.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from stc.core.config import ResourceConfig
from stc.core.logging_setup import get_logger
from stc.runtime.hardware import GpuInfo, detect_gpu
from stc.runtime.lifecycle_log import LifecycleLog
from stc.runtime.monitor import ResourceMonitor

_log = get_logger("runtime.arbiter")

ASSISTANT = "assistant"
CHATBOT = "chatbot"
"""The two role names, as plain strings.

Strings rather than an import of `intelligence.model_registry.ModelRole`: this
layer sits below that one and may not import it. The enum's `.value` is these
exact strings, so callers pass `role.value` and nothing is duplicated in
meaning — only in spelling, which the tests pin.
"""


@dataclass(frozen=True, slots=True)
class DualModelCapability:
    """Whether this machine may hold both models, and why not when it may not.

    The reasons are kept as a list rather than collapsed to the first failure,
    because "you need more memory" is misleading advice on a machine that also
    has four cores and no usable GPU.
    """

    allowed: bool
    available_ram_mb: int
    logical_cores: int
    gpu: GpuInfo
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "availableRamMb": self.available_ram_mb,
            "logicalCores": self.logical_cores,
            "gpu": self.gpu.to_dict(),
            "reasons": list(self.reasons),
        }


@dataclass(frozen=True, slots=True)
class ArbiterDecision:
    """The answer to "may I load?"."""

    allowed: bool
    reason: str = ""
    """Empty when allowed. Otherwise a sentence written for the user."""

    evicted: tuple[str, ...] = ()
    """Roles whose model was released to make room for this one."""

    dual: bool = False
    """True when the decision left another model resident alongside this one."""


@dataclass(slots=True)
class _Participant:
    """One role's model, as the arbiter can see it."""

    role: str
    is_loaded: Callable[[], bool]
    is_busy: Callable[[], bool]
    unload: Callable[[str], bool]
    pending_release: str = ""
    """Set when an eviction was wanted and the model was busy. The housekeeping
    tick retries it, so a request that finishes after a page change still
    ends with its model released rather than resident for ever."""


class ModelArbiter:
    """Decides which model may be resident, and releases the one that may not."""

    def __init__(
        self,
        config: ResourceConfig,
        monitor: ResourceMonitor,
        lifecycle: LifecycleLog | None = None,
        gpu_probe: Callable[[], GpuInfo] | None = None,
    ) -> None:
        self._config = config
        self._monitor = monitor
        self._log = lifecycle
        self._gpu_probe = gpu_probe or detect_gpu
        self._lock = threading.RLock()
        self._participants: dict[str, _Participant] = {}
        self._owner = ""
        """The role whose model was most recently admitted. §6's session rule:
        while a user keeps talking to one page, its model stays the active one
        and the mere existence of the other page changes nothing."""

    # --- registration --------------------------------------------------------

    def register(
        self,
        role: str,
        *,
        is_loaded: Callable[[], bool],
        is_busy: Callable[[], bool],
        unload: Callable[[str], bool],
    ) -> None:
        """Tell the arbiter how to observe and release one role's model."""
        with self._lock:
            self._participants[role] = _Participant(
                role=role, is_loaded=is_loaded, is_busy=is_busy, unload=unload
            )

    # --- capability ----------------------------------------------------------

    def dual_model_capability(self) -> DualModelCapability:
        """Measure the machine against every dual-model condition.

        Called at the moment of a second load rather than cached, because
        available memory is the condition most likely to have changed since
        the last time anyone asked.
        """
        snapshot = self._monitor.sample(force=True)
        gpu = self._gpu_probe()
        config = self._config
        reasons: list[str] = []

        if not config.dual_model_enabled:
            reasons.append("dual-model mode is switched off")

        if not snapshot.valid:
            # No measurement means no approval. The exception exists for
            # machines that can be *shown* to have room, and an unmeasurable
            # machine has not shown anything.
            reasons.append("memory could not be measured")
        elif snapshot.available_ram_mb < config.dual_model_min_available_ram_mb:
            reasons.append(
                f"{snapshot.available_ram_mb} MB free, "
                f"{config.dual_model_min_available_ram_mb} MB needed"
            )

        cores = snapshot.logical_cores if snapshot.valid else 0
        if cores < config.dual_model_min_logical_cores:
            reasons.append(
                f"{cores} logical cores, {config.dual_model_min_logical_cores} needed"
            )

        if config.dual_model_requires_gpu:
            if not gpu.present:
                reasons.append("no suitable GPU")
            elif gpu.vram_mb < config.dual_model_min_vram_mb:
                reasons.append(
                    f"GPU has {gpu.vram_mb} MB, {config.dual_model_min_vram_mb} MB needed"
                )
            elif not gpu.offload_supported:
                reasons.append("the model runtime cannot use this GPU")

        return DualModelCapability(
            allowed=not reasons,
            available_ram_mb=snapshot.available_ram_mb,
            logical_cores=cores,
            gpu=gpu,
            reasons=reasons,
        )

    # --- admission -----------------------------------------------------------

    def acquire(self, role: str, estimate_mb: int = 0) -> ArbiterDecision:
        """Ask permission for `role` to load, releasing the other if required.

        Blocking, and always called from the worker thread that is about to
        perform the load — an unload here can take a moment, and it must have
        finished before the next allocation starts.
        """
        with self._lock:
            others = [
                participant for name, participant in self._participants.items()
                if name != role and participant.is_loaded()
            ]

        if not others:
            self._note("MODEL_ADMITTED", role, reason="nothing else resident")
            with self._lock:
                self._owner = role
            return ArbiterDecision(allowed=True)

        capability = self.dual_model_capability()
        self._note(
            "DUAL_MODEL_CHECK",
            role,
            allowed=capability.allowed,
            availableRamMb=capability.available_ram_mb,
            cores=capability.logical_cores,
            gpu=capability.gpu.suitable,
            reason="; ".join(capability.reasons) or None,
        )

        if capability.allowed and self._both_fit(estimate_mb):
            _log.info(
                "Dual-model mode approved for %s alongside %s",
                role, ", ".join(p.role for p in others),
            )
            self._note("DUAL_MODEL_APPROVED", role, ok=True)
            with self._lock:
                self._owner = role
            return ArbiterDecision(allowed=True, dual=True)

        # Single-model machine, which is the normal case: the other model has
        # to go before this one arrives.
        evicted: list[str] = []
        for other in others:
            if other.is_busy():
                reason = (
                    "The assistant is still working on the previous request."
                    if other.role == ASSISTANT
                    else "The chat is still working on the previous message."
                )
                self._note("MODEL_ADMISSION_REFUSED", role, other=other.role, ok=False,
                           reason="the other model is mid-request")
                _log.info("Refused %s: %s is busy", role, other.role)
                return ArbiterDecision(allowed=False, reason=reason)

            if other.unload(f"exclusivity: {role} needs the memory"):
                evicted.append(other.role)
                self._note("MODEL_EVICTED", other.role, forRole=role, ok=True)
            elif other.is_loaded():
                # Refused for a reason the arbiter cannot see -- a lock held
                # elsewhere, most likely. Refusing is the safe direction: two
                # resident models is precisely what this class exists to
                # prevent.
                self._note("MODEL_ADMISSION_REFUSED", role, other=other.role, ok=False,
                           reason="the other model could not be released")
                return ArbiterDecision(
                    allowed=False,
                    reason="I couldn't free enough memory just now. Try again in a moment.",
                )

        with self._lock:
            self._owner = role
        return ArbiterDecision(allowed=True, evicted=tuple(evicted))

    def _both_fit(self, estimate_mb: int) -> bool:
        """Would a second model still leave STC inside its own ceiling?

        The hardware conditions are about the machine; this is about STC. Both
        have to hold, and this one is checked second because it is the one
        that a 32 GB workstation can still fail.
        """
        if estimate_mb <= 0:
            return True
        snapshot = self._monitor.sample(force=True)
        if not snapshot.valid:
            return False
        projected = snapshot.process_ram_mb + estimate_mb
        fits = projected < self._config.process_hard_limit_mb
        if not fits:
            _log.info(
                "Dual-model mode refused on STC's own ceiling: %.0f + %d MB >= %d MB",
                snapshot.process_ram_mb, estimate_mb, self._config.process_hard_limit_mb,
            )
        return fits

    # --- exclusivity on page changes ----------------------------------------

    def request_exclusive(self, role: str, reason: str = "page change") -> list[str]:
        """Release every *other* role's model, if it is safe to do so.

        This is what opening the Assistant or the Chatbot calls. It never
        loads anything — the incoming page's model stays absent until a
        request needs it — and it never interrupts work: a model that is
        mid-generation is marked instead, and released by `tick` once the
        generation ends.

        Returns the roles actually released.
        """
        released: list[str] = []
        with self._lock:
            others = [
                participant for name, participant in self._participants.items()
                if name != role
            ]

        for other in others:
            if not other.is_loaded():
                other.pending_release = ""
                continue
            if other.is_busy():
                other.pending_release = reason
                _log.info(
                    "Deferred releasing the %s model: a request is in flight", other.role
                )
                self._note("MODEL_RELEASE_DEFERRED", other.role, reason=reason)
                continue
            if other.unload(reason):
                released.append(other.role)
                other.pending_release = ""
                self._note("MODEL_EVICTED", other.role, forRole=role, reason=reason, ok=True)
        return released

    def tick(self) -> None:
        """Retry deferred releases. Called from the housekeeping timer.

        Non-blocking by construction: `is_busy` is a plain read and `unload`
        is the model layer's non-blocking variant, because this runs on the UI
        thread.
        """
        with self._lock:
            pending = [p for p in self._participants.values() if p.pending_release]

        for participant in pending:
            if not participant.is_loaded():
                participant.pending_release = ""
                continue
            if participant.is_busy():
                continue
            reason = participant.pending_release
            if participant.unload(reason):
                participant.pending_release = ""
                self._note("MODEL_EVICTED", participant.role, reason=reason, ok=True)

    # --- reading -------------------------------------------------------------

    @property
    def owner(self) -> str:
        """The role that most recently had a load admitted."""
        return self._owner

    def resident(self) -> list[str]:
        with self._lock:
            return [
                name for name, participant in self._participants.items()
                if participant.is_loaded()
            ]

    def status(self) -> dict[str, Any]:
        """Diagnostics. Carries no model names — roles only."""
        resident = self.resident()
        return {
            "resident": resident,
            "residentCount": len(resident),
            "owner": self._owner,
            "dualModel": self.dual_model_capability().to_dict(),
        }

    # --- internals -----------------------------------------------------------

    def _note(self, event: str, role: str, **fields: Any) -> None:
        """Record one arbitration decision with the memory that produced it.

        The memory figures are defaults rather than overrides: a caller that
        already force-sampled -- the dual-model check does -- has the more
        precise number of the two, and its value stands.
        """
        if self._log is None:
            return
        snapshot = self._monitor.sample()
        fields.setdefault("processRamMb", round(snapshot.process_ram_mb, 1))
        fields.setdefault("availableRamMb", snapshot.available_ram_mb)
        self._log.record(event, role=role, **fields)
