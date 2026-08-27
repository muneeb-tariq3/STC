"""Model lifecycle — lazy load, warm window, idle unload.

The whole point of this class is that STC's resident footprint stays in the
tens of megabytes until the moment a model is genuinely needed, and returns
there afterwards.

    ABSENT -> (first escalation) -> LOADING -> READY -> (idle) -> ABSENT

Load happens on the heavy worker thread and never on the UI thread. Only one
load or generation runs at a time, enforced by a lock rather than by hope: two
concurrent model loads on an 8 GB machine is an out-of-memory kill.

**One instance per role, and at most one resident at a time.** STC runs two
models -- an intent model behind the Assistant and a conversational model
behind the Chatbot -- and this class is instantiated once for each. Which of
them may be in memory is not decided here: `ensure_loaded` asks
`runtime.arbiter.ModelArbiter`, which releases the other role's model or
refuses this one. Three gates therefore stand between a request and an
allocation, and each asks a different question:

    ResourcePolicy   has the *machine* room?
    ResourceManager  would *STC* stay under its own 3 GB ceiling?
    ModelArbiter     is another model resident, and may they coexist?

All three have to say yes. None of them is bypassable, and none of them can
answer for another.
"""

from __future__ import annotations

import threading
import time
from enum import Enum
from pathlib import Path

from stc.core.config import ChatConfig, IntelligenceConfig
from stc.core.errors import IntelligenceError, ModelUnavailableError, ResourceExhaustedError
from stc.core.events import Event, EventBus
from stc.core.limits import clamp_chat_context
from stc.core.logging_setup import get_logger
from stc.intelligence.context_budget import (
    MIN_OUTPUT_TOKENS,
    SAFETY_MARGIN_TOKENS,
    Budget,
    TokenCounter,
    clamp_context,
    count_tokens,
    plan,
    plan_chat,
)
from stc.intelligence.model_registry import ModelDescriptor, ModelRole, describe
from stc.intelligence.runtime import (
    GenerationRequest,
    GenerationResult,
    LlamaCppRuntime,
    SlmRuntime,
)
from stc.runtime.arbiter import ModelArbiter
from stc.runtime.policy import ModelDemand, ResourcePolicy
from stc.runtime.resource_manager import ResourceManager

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
        resources: ResourceManager | None = None,
        role: ModelRole = ModelRole.ASSISTANT,
        arbiter: ModelArbiter | None = None,
    ) -> None:
        self._config = config
        self._models_dir = models_dir
        self._policy = policy
        self._events = events
        self._runtime: SlmRuntime = runtime or LlamaCppRuntime()
        # The central resource manager, when there is one. Two things go
        # through it and neither belongs here: STC's own memory ceiling (this
        # class knows what a load will cost, not what the process is already
        # using) and the lifecycle log.
        self._resources = resources
        self._role = role
        # Model exclusivity. Optional so a manager is still constructible
        # alone in a test; when absent this instance behaves as the only model
        # in the process, which is exactly what it then is.
        self._arbiter = arbiter
        if arbiter is not None:
            arbiter.register(
                role.value,
                is_loaded=lambda: self._state is ModelState.READY,
                is_busy=lambda: self.is_busy,
                # The arbiter runs on both the worker (admission) and the UI
                # thread (deferred release), so it gets the non-blocking
                # variant: waiting on the model lock from the UI thread is the
                # freeze this whole design exists to avoid.
                unload=lambda reason: self.unload(reason=reason, blocking=False),
            )

        self._descriptor: ModelDescriptor = describe(config.model_id, role)
        self._state = ModelState.ABSENT
        self._last_used = 0.0
        self._context_tokens = 0
        self._failure_reason = ""
        self._lock = threading.RLock()
        # Read without the lock, and that is the point: `unload` must be able
        # to find out that inference is running *without* waiting for it. A
        # blocking check would put the housekeeping tick — which runs on the
        # UI thread — behind a twelve-second generation.
        self._inference_depth = 0

    # --- state ---------------------------------------------------------------

    @property
    def role(self) -> ModelRole:
        return self._role

    @property
    def state(self) -> ModelState:
        return self._state

    def _clamp(self, requested: int) -> int:
        """The one path from a number to a context window, per role.

        Two ceilings rather than one, for the reason `core.limits` gives: a
        sentence-to-JSON call has no use for more than 1024 tokens, and a
        conversation carrying its last few turns has an obvious use for 2048.
        Neither can be raised from a settings file.
        """
        if self._role is ModelRole.CHATBOT:
            return clamp_chat_context(requested)
        return clamp_context(requested)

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

    def switch(self, model_id: str) -> bool:
        """Change which descriptor this role loads next, for a new persona.

        Refuses while a generation is in flight -- swapping the weights out
        from under a running inference is the same crash `unload` exists to
        avoid, so the caller is told "not now" rather than the model being
        pulled mid-answer. Never loads anything itself: the next request
        loads the new descriptor lazily, exactly as the first request after
        startup does.
        """
        with self._lock:
            if self.is_busy:
                return False
            if model_id == self._descriptor.id:
                return True
            if self._state in (ModelState.READY, ModelState.LOADING):
                if not self.unload(reason=f"switching to {model_id}"):
                    return False
            self._config.model_id = model_id
            self._descriptor = describe(model_id, self._role)
            self._failure_reason = ""
            if self._state is ModelState.FAILED or self._state is ModelState.UNAVAILABLE:
                self._state = ModelState.ABSENT
            return True

    # --- lifecycle -----------------------------------------------------------

    def ensure_loaded(self) -> bool:
        """Load the model if it isn't already. Returns True when usable.

        Blocking — always called from the heavy worker pool.

        Four things happen, in this order and for this reason:

            1. the arbiter releases the other role's model, if one is resident
            2. the policy asks whether the *machine* now has room
            3. the resource manager asks whether *STC* would stay under 3 GB
            4. the runtime loads

        Steps 2 and 3 both measure, and step 1 is what they measure *after*.
        Any other order asks whether there is room while the memory in
        question is still being held by something this method was about to
        release.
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

            # Recorded before any gate runs, so the log shows refusals as well
            # as loads. A model that is never admitted leaves no MODEL_LOAD
            # line, and "nothing happened" is indistinguishable from "nobody
            # asked" without this.
            if self._resources is not None:
                self._resources.note_model_event(
                    "MODEL_LOAD_REQUEST", role=self._role.value
                )

            # Exclusivity comes first, and the order is load-bearing rather
            # than stylistic. Both gates below measure free memory, and on an
            # 8 GB machine the memory the other model is holding is exactly
            # the memory this one needs. Asking "is there room?" before
            # releasing it produced a machine on which the second model could
            # never load at all -- the gate refused, so the eviction that
            # would have satisfied it never ran.
            #
            # The estimate here is provisional: the real context comes from
            # the policy below, and the resource manager re-checks with the
            # granted figure. It is only used to decide whether both models
            # could have coexisted, and a full-context estimate is the
            # conservative direction to be wrong in.
            if self._arbiter is not None:
                provisional = self._descriptor.ram_estimate_mb(
                    self._clamp(self._config.context_tokens)
                )
                verdict = self._arbiter.acquire(self._role.value, provisional)
                if not verdict.allowed:
                    _log.info("Model load refused by the arbiter: %s", verdict.reason)
                    self._state = ModelState.ABSENT
                    self._events.publish(
                        Event.MODEL_FAILED, source="model_manager",
                        role=self._role.value, reason=verdict.reason,
                    )
                    raise ResourceExhaustedError(verdict.reason)

            decision = self._policy.may_load_model(ModelDemand.from_config(self._config))
            if not decision.allowed:
                _log.info("Model load refused by policy: %s", decision.reason)
                self._events.publish(
                    Event.MODEL_FAILED, source="model_manager",
                    role=self._role.value, reason=decision.reason,
                )
                self._note_failure("the machine is short of memory")
                raise ResourceExhaustedError(decision.reason)

            self._state = ModelState.LOADING
            self._events.publish(
                Event.MODEL_LOADING, source="model_manager",
                model=self._descriptor.id, role=self._role.value,
            )

            threads = self._config.threads or self._policy.recommended_threads()
            # `clamp_context` is the only path to a context size, so neither a
            # settings file, an environment override nor a policy decision can
            # raise the window above the ceiling — only lower it.
            context = self._clamp(decision.context_tokens or self._config.context_tokens)

            # Second gate, and a different question from the policy's. The
            # policy asks whether the *machine* has room; this asks whether
            # STC would still be inside its own 3 GB ceiling afterwards. Both
            # have to say yes, and neither is bypassable.
            estimate = self._descriptor.ram_estimate_mb(context)
            if self._resources is not None:
                permitted, why = self._resources.headroom_for(estimate)
                if not permitted:
                    _log.info("Model load refused by the resource manager: %s", why)
                    self._state = ModelState.ABSENT
                    self._resources.note_model_event(
                        "MODEL_LOAD_FAILED", role=self._role.value,
                        reason="over the process ceiling", ok=False,
                    )
                    self._events.publish(
                        Event.MODEL_FAILED, source="model_manager",
                        role=self._role.value, reason=why,
                    )
                    raise ResourceExhaustedError(why)

            started = time.monotonic()
            if self._resources is not None:
                self._resources.note_model_event(
                    "MODEL_LOAD", role=self._role.value,
                    contextTokens=context, threads=threads, estimateMb=estimate,
                )

            try:
                self._runtime.load(
                    self.weights_path(), self._descriptor,
                    context_tokens=context, threads=threads,
                )
            except (IntelligenceError, ModelUnavailableError) as exc:
                self._state = ModelState.FAILED
                self._failure_reason = exc.detail or exc.user_message
                self._events.publish(
                    Event.MODEL_FAILED, source="model_manager",
                    role=self._role.value, reason=exc.user_message,
                )
                if self._resources is not None:
                    self._resources.note_model_event(
                        "MODEL_LOAD_FAILED", role=self._role.value, ok=False,
                        durationMs=int((time.monotonic() - started) * 1000),
                        reason=exc.user_message,
                    )
                _log.error("Model load failed: %s", self._failure_reason)
                return False

            self._state = ModelState.READY
            self._context_tokens = context
            self._last_used = time.monotonic()
            self._events.publish(
                Event.MODEL_READY, source="model_manager",
                model=self._descriptor.id, role=self._role.value, contextTokens=context,
            )
            if self._resources is not None:
                self._resources.note_model_event(
                    "MODEL_READY", role=self._role.value, ok=True,
                    contextTokens=context,
                    durationMs=int((time.monotonic() - started) * 1000),
                )
            return True

    @property
    def context_tokens(self) -> int:
        """The window in force, already clamped. Zero when nothing is loaded."""
        return self._context_tokens

    def budget(self) -> Budget:
        """How the current (or prospective) window divides up.

        Callers ask before building a prompt, which is the only order that
        works: a prompt built first and measured afterwards has already been
        paid for.
        """
        divide = plan_chat if self._role is ModelRole.CHATBOT else plan
        return divide(
            self._context_tokens or self._clamp(self._config.context_tokens),
            self._config.max_output_tokens,
        )

    def token_counter(self) -> TokenCounter | None:
        """The loaded model's tokenizer, or None when nothing is loaded."""
        counter = getattr(self._runtime, "count_tokens", None)
        if counter is None or not self._runtime.is_loaded:
            return None
        return counter

    def generate(self, request: GenerationRequest) -> GenerationResult:
        """Run one generation, loading the model first if needed."""
        if not self.ensure_loaded():
            raise ModelUnavailableError(
                "The local assistant isn't available right now.",
                detail=self._failure_reason or f"state={self._state.value}",
            )

        with self._lock:
            request.max_tokens = min(request.max_tokens, self._config.max_output_tokens)
            self._enforce_window(request)
            # Raised inside the lock and lowered in `finally`, so the window in
            # which `unload` sees "busy" is exactly the window in which the
            # weights are being read. No prompt or output text is logged —
            # only sizes.
            self._inference_depth += 1
            if self._resources is not None:
                self._resources.note_model_event(
                    "INFERENCE_START", role=self._role.value,
                    maxTokens=request.max_tokens, contextTokens=self._context_tokens,
                )
            try:
                result = self._runtime.generate(request)
            except Exception:
                if self._resources is not None:
                    self._resources.note_model_event(
                        "INFERENCE_END", role=self._role.value, ok=False
                    )
                raise
            finally:
                self._inference_depth -= 1
                self._last_used = time.monotonic()

        if self._resources is not None:
            self._resources.note_model_event(
                "INFERENCE_END", role=self._role.value, ok=True,
                tokens=result.tokens_generated, durationMs=result.duration_ms,
            )
        _log.debug(
            "Generated %d tokens in %d ms", result.tokens_generated, result.duration_ms
        )
        return result

    def _enforce_window(self, request: GenerationRequest) -> None:
        """Last check before tokens are spent: does this call fit the window?

        The prompt was already fitted to a budget by the caller, but the
        caller measured against the window it *expected*. Between then and now
        the policy may have loaded the model at a reduced context. Rather than
        let llama.cpp quietly drop the front of the system prompt — which
        costs the rules and half the catalogue, with no error anywhere — the
        answer is shortened, and if even that will not do, the call is refused.
        """
        counter = self.token_counter()
        window = self._context_tokens or self._clamp(self._config.context_tokens)
        prompt_tokens = (
            count_tokens(request.system_prompt, counter)
            + count_tokens(request.user_prompt, counter)
            + SAFETY_MARGIN_TOKENS
        )

        available = window - prompt_tokens
        if available >= request.max_tokens:
            return

        if available < MIN_OUTPUT_TOKENS:
            raise IntelligenceError(
                "That was too long for me to work with.",
                detail=(
                    f"prompt {prompt_tokens} tokens leaves {available} of a "
                    f"{window}-token window; need {MIN_OUTPUT_TOKENS}"
                ),
            )

        _log.info(
            "Answer shortened to %d tokens: prompt is %d of a %d-token window",
            available, prompt_tokens, window,
        )
        request.max_tokens = available

    @property
    def is_busy(self) -> bool:
        """True while a generation is reading the weights."""
        return self._inference_depth > 0

    def unload(self, reason: str = "idle", *, blocking: bool = True) -> bool:
        """Release the model. Safe to call in any state.

        Refuses in exactly one situation: a generation is in flight. Freeing
        the weights under a running inference is a crash, and *waiting* for it
        on the UI thread is a freeze — so the caller is told "not now" and the
        idle rule picks it up on a later tick.

        `blocking=False` is for callers on the UI thread: they take the lock
        only if it is free.
        """
        if self.is_busy:
            _log.debug("Not unloading while inference is running (%s)", reason)
            return False

        if not self._lock.acquire(blocking=blocking):
            _log.debug("Model lock busy; deferring unload (%s)", reason)
            return False
        try:
            if self._state not in (ModelState.READY, ModelState.LOADING):
                return False
            if self.is_busy:  # raised between the check above and the lock
                return False
            started = time.monotonic()
            self._runtime.unload()
            self._state = ModelState.ABSENT
            self._context_tokens = 0
            self._events.publish(
                Event.MODEL_UNLOADED, source="model_manager",
                role=self._role.value, reason=reason,
            )
            if self._resources is not None:
                self._resources.note_model_event(
                    "MODEL_UNLOAD", role=self._role.value, reason=reason, ok=True,
                    durationMs=int((time.monotonic() - started) * 1000),
                )
            _log.info("Model unloaded (%s)", reason)
            return True
        finally:
            self._lock.release()

    def tick(self) -> None:
        """Periodic housekeeping. Called by the application's slow timer.

        Two independent triggers release the model: sustained idleness, and
        memory pressure. The second matters more — it is what stops STC from
        being the reason another application fails to allocate.
        """
        if self._state is not ModelState.READY:
            return

        # Both branches are non-blocking: `tick` runs on the UI thread.
        if self._policy.should_unload():
            self.unload(reason="memory pressure", blocking=False)
            return

        idle_for = time.monotonic() - self._last_used
        if idle_for >= self._config.idle_unload_seconds:
            self.unload(reason=f"idle {int(idle_for)}s", blocking=False)

    def reset_failure(self) -> None:
        """Clear a failed state so the user can retry deliberately."""
        with self._lock:
            if self._state is ModelState.FAILED:
                self._state = ModelState.ABSENT
                self._failure_reason = ""

    def shutdown(self) -> None:
        """Release at exit, giving an in-flight generation a moment to finish.

        Waiting is safe here and nowhere else: shutdown does not run on the UI
        thread's hot path, and a few seconds is better than tearing the
        weights out from under a generation that was about to answer.
        """
        deadline = time.monotonic() + 5.0
        while self.is_busy and time.monotonic() < deadline:
            time.sleep(0.05)
        self.unload(reason="shutdown")

    def _note_failure(self, reason: str) -> None:
        if self._resources is not None:
            self._resources.note_model_event(
                "MODEL_LOAD_FAILED", role=self._role.value, ok=False, reason=reason
            )

    # --- diagnostics ---------------------------------------------------------

    def status(self) -> dict[str, object]:
        """What the UI is allowed to know.

        Deliberately anonymous. The role, the state and the memory figures are
        all the interface needs to say "Ready", "Loading" or "not installed",
        and the model's name, quantisation, parameter count and file path are
        none of a user's business -- naming the model in the window is how a
        product ends up with a support queue about a filename. `describe()`
        below carries the same facts under their real names for the log and
        for whoever is reading it deliberately.
        """
        return {
            "role": self._role.value,
            "state": self._state.value,
            "busy": self.is_busy,
            "installed": self.is_installed(),
            "enabled": self._config.enabled,
            "contextTokens": self._context_tokens,
            "maxContextTokens": self._clamp(0),
            "estimatedRamMb": self._descriptor.ram_estimate_mb(
                self._clamp(self._context_tokens or self._config.context_tokens)
            ),
            "failureReason": self._failure_reason,
        }

    def describe(self) -> dict[str, object]:
        """The full picture, for the log and for diagnostics.

        Never handed to QML -- `status()` is what crosses that boundary. This
        exists so the information is *recorded* rather than lost: a support
        question about which weights a machine is running has to be
        answerable, just not from the window.
        """
        return {
            **self.status(),
            "modelId": self._descriptor.id,
            "displayName": self._descriptor.display_name,
            "quantization": self._descriptor.quantization,
            "parameters": self._descriptor.parameters,
            "thinking": self._config.thinking,
            "weightsPath": str(self.weights_path()),
            "expectedFilename": self._descriptor.filename,
            "runtime": self._runtime.describe(),
        }


class ChatModelManager(ModelManager):
    """The conversational model's manager.

    A distinct class for one reason, stated plainly because it is otherwise
    mysterious: STC's service container is keyed by type, and there are now two
    `ModelManager` instances that must be resolvable independently. Subclassing
    is the smallest honest way to give the second one its own key without
    turning the container into a string-keyed registry, which would lose the
    type checking everywhere else in the application.

    It adds no behaviour. The role it fixes is the only difference, and every
    rule — the arbiter, the ceiling, the idle unload — is the base class's.
    """

    def __init__(
        self,
        config: ChatConfig,
        models_dir: Path,
        policy: ResourcePolicy,
        events: EventBus,
        runtime: SlmRuntime | None = None,
        resources: ResourceManager | None = None,
        arbiter: ModelArbiter | None = None,
    ) -> None:
        super().__init__(
            config,  # type: ignore[arg-type]
            models_dir,
            policy,
            events,
            runtime=runtime,
            resources=resources,
            role=ModelRole.CHATBOT,
            arbiter=arbiter,
        )
