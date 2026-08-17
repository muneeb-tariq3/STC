"""Model lifecycle — lazy load, warm window, idle unload.

The whole point of this class is that STC's resident footprint stays in the
tens of megabytes until the moment a model is genuinely needed, and returns
there afterwards.

    ABSENT -> (first escalation) -> LOADING -> READY -> (idle) -> ABSENT

Load happens on the heavy worker thread and never on the UI thread. Only one
load or generation runs at a time, enforced by a lock rather than by hope: two
concurrent 4B loads on an 8 GB machine is an out-of-memory kill.
"""

from __future__ import annotations

import threading
import time
from enum import Enum
from pathlib import Path

from stc.core.config import IntelligenceConfig
from stc.core.errors import IntelligenceError, ModelUnavailableError, ResourceExhaustedError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.intelligence.model_registry import ModelDescriptor, describe
from stc.intelligence.runtime import (
    GenerationRequest,
    GenerationResult,
    LlamaCppRuntime,
    SlmRuntime,
)
from stc.runtime.policy import ResourcePolicy

_log = get_logger("intelligence.manager")


class ModelState(str, Enum):
    ABSENT = "absent"
    """Not in memory. The normal resting state."""

    LOADING = "loading"
    READY = "ready"
    FAILED = "failed"
    """A load failed; retried only on explicit user action, not per command."""

    UNAVAILABLE = "unavailable"
    """Weights or runtime not installed on this machine."""


class ModelManager:
    def __init__(
        self,
        config: IntelligenceConfig,
        models_dir: Path,
        policy: ResourcePolicy,
        events: EventBus,
        runtime: SlmRuntime | None = None,
    ) -> None:
        self._config = config
        self._models_dir = models_dir
        self._policy = policy
        self._events = events
        self._runtime: SlmRuntime = runtime or LlamaCppRuntime()

        self._descriptor: ModelDescriptor = describe(config.model_id)
        self._state = ModelState.ABSENT
        self._last_used = 0.0
        self._context_tokens = 0
        self._failure_reason = ""
        self._lock = threading.RLock()

    # --- state ---------------------------------------------------------------

    @property
    def state(self) -> ModelState:
        return self._state

    @property
    def descriptor(self) -> ModelDescriptor:
        return self._descriptor

    def weights_path(self) -> Path:
        return self._descriptor.path_in(self._models_dir)

    def is_installed(self) -> bool:
        """True when the weights file exists. Cheap; safe to call often."""
        return self.weights_path().exists()

    def is_available(self) -> bool:
        """True when a generation could plausibly succeed right now."""
        if not self._config.enabled or not self.is_installed():
            return False
        return self._state in (ModelState.ABSENT, ModelState.READY, ModelState.LOADING)

    # --- lifecycle -----------------------------------------------------------

    def ensure_loaded(self) -> bool:
        """Load the model if it isn't already. Returns True when usable.

        Blocking — always called from the heavy worker pool.
        """
        with self._lock:
            if self._state is ModelState.READY:
                return True
            if self._state is ModelState.FAILED:
                _log.debug("Not retrying a failed load: %s", self._failure_reason)
                return False
            if not self._config.enabled:
                return False

            if not self.is_installed():
                self._state = ModelState.UNAVAILABLE
                _log.info("Model weights not installed at %s", self.weights_path())
                return False

            decision = self._policy.may_load_model()
            if not decision.allowed:
                _log.info("Model load refused by policy: %s", decision.reason)
                self._events.publish(
                    Event.MODEL_FAILED, source="model_manager", reason=decision.reason
                )
                raise ResourceExhaustedError(decision.reason)

            self._state = ModelState.LOADING
            self._events.publish(
                Event.MODEL_LOADING, source="model_manager", model=self._descriptor.id
            )

            threads = self._config.threads or self._policy.recommended_threads()
            context = decision.context_tokens or self._config.context_tokens

            try:
                self._runtime.load(
                    self.weights_path(), self._descriptor,
                    context_tokens=context, threads=threads,
                )
            except (IntelligenceError, ModelUnavailableError) as exc:
                self._state = ModelState.FAILED
                self._failure_reason = exc.detail or exc.user_message
                self._events.publish(
                    Event.MODEL_FAILED, source="model_manager", reason=exc.user_message
                )
                _log.error("Model load failed: %s", self._failure_reason)
                return False

            self._state = ModelState.READY
            self._context_tokens = context
            self._last_used = time.monotonic()
            self._events.publish(
                Event.MODEL_READY, source="model_manager",
                model=self._descriptor.id, contextTokens=context,
            )
            return True

    def generate(self, request: GenerationRequest) -> GenerationResult:
        """Run one generation, loading the model first if needed."""
        if not self.ensure_loaded():
            raise ModelUnavailableError(
                "The local assistant isn't available right now.",
                detail=self._failure_reason or f"state={self._state.value}",
            )

        with self._lock:
            request.max_tokens = min(request.max_tokens, self._config.max_output_tokens)
            result = self._runtime.generate(request)
            self._last_used = time.monotonic()

        _log.debug(
            "Generated %d tokens in %d ms", result.tokens_generated, result.duration_ms
        )
        return result

    def unload(self, reason: str = "idle") -> None:
        """Release the model. Safe to call in any state."""
        with self._lock:
            if self._state not in (ModelState.READY, ModelState.LOADING):
                return
            self._runtime.unload()
            self._state = ModelState.ABSENT
            self._context_tokens = 0
            self._events.publish(Event.MODEL_UNLOADED, source="model_manager", reason=reason)
            _log.info("Model unloaded (%s)", reason)

    def tick(self) -> None:
        """Periodic housekeeping. Called by the application's slow timer.

        Two independent triggers release the model: sustained idleness, and
        memory pressure. The second matters more — it is what stops STC from
        being the reason another application fails to allocate.
        """
        if self._state is not ModelState.READY:
            return

        if self._policy.should_unload():
            self.unload(reason="memory pressure")
            return

        idle_for = time.monotonic() - self._last_used
        if idle_for >= self._config.idle_unload_seconds:
            self.unload(reason=f"idle {int(idle_for)}s")

    def reset_failure(self) -> None:
        """Clear a failed state so the user can retry deliberately."""
        with self._lock:
            if self._state is ModelState.FAILED:
                self._state = ModelState.ABSENT
                self._failure_reason = ""

    def shutdown(self) -> None:
        self.unload(reason="shutdown")

    # --- diagnostics ---------------------------------------------------------

    def status(self) -> dict[str, object]:
        return {
            "state": self._state.value,
            "modelId": self._descriptor.id,
            "displayName": self._descriptor.display_name,
            "installed": self.is_installed(),
            "enabled": self._config.enabled,
            "contextTokens": self._context_tokens,
            "estimatedRamMb": self._descriptor.ram_estimate_mb(
                self._context_tokens or self._config.context_tokens
            ),
            "weightsPath": str(self.weights_path()),
            "failureReason": self._failure_reason,
            "runtime": self._runtime.describe(),
        }
