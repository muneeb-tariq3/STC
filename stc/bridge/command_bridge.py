"""The command entry point for QML.

Everything the user types into the command bar, says out loud, or picks from
the palette arrives here. The bridge does three things and no more: it hands
the text to the router **on a worker thread**, it marshals the result back to
the UI thread, and it re-emits that result as Qt signals.

Running the router on the UI thread would freeze the window for the length of
an SLM inference — seconds on a 6th-generation i5. That is the single most
important threading decision in the application.
"""

from __future__ import annotations

from concurrent.futures import Future
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from stc.bridge.base import BridgeObject, guarded
from stc.commands.catalogue import capabilities, catalogue, categories, surfaces
from stc.commands.intent import Intent
from stc.commands.router import CommandRouter
from stc.commands.vocabulary import parse_action
from stc.core.logging_setup import get_logger
from stc.core.result import CommandResult
from stc.core.workers import WorkerPool
from stc.models.command import InputMode
from stc.runtime.jobs import BackgroundJobRegistry
from stc.runtime.lifecycle_log import LifecycleLog

_log = get_logger("bridge.command")


class CommandBridge(BridgeObject):
    busyChanged = Signal(bool)
    resultReady = Signal("QVariant")
    """The full result envelope — status, message, data, missing entities."""

    messageReady = Signal(str)
    """Just the spoken/displayed sentence, for the toast and the voice overlay."""

    navigationRequested = Signal(str, "QVariant")
    inputNeeded = Signal(str, "QVariant")
    """A command understood but incomplete. Carries the question and the list
    of missing entities so the UI can prompt for exactly what's absent."""

    confirmationNeeded = Signal(str, str)
    """(question, original text) for destructive actions."""

    spokenReplyRequested = Signal(str)
    """A reply that should be read aloud, because the command was spoken."""

    confirmationResolved = Signal()
    """The pending confirmation is no longer pending — confirmed, cancelled, or
    superseded. The dialog closes on this rather than tracking its own state."""

    def __init__(
        self,
        router: CommandRouter,
        workers: WorkerPool,
        jobs: BackgroundJobRegistry | None = None,
        lifecycle: LifecycleLog | None = None,
    ) -> None:
        super().__init__()
        self._router = router
        self._workers = workers
        # The lifecycle log, for the two records that bracket a request. It
        # gets the request number, the outcome and the duration -- never the
        # sentence, which stays in the job's in-memory context.
        self._lifecycle = lifecycle
        # Where work outlives the page that asked for it. A submission with a
        # channel is registered here, so the answer survives the page being
        # destroyed and is waiting when it comes back. Optional, because the
        # bridge is constructed bare in several tests.
        self._jobs = jobs
        self._busy = False
        self._pending_confirmation: str = ""
        self._pending_mode: InputMode = InputMode.UI
        self._last_request = 0

    def _next_request(self) -> int:
        """Hand out the token that ties a result back to the caller.

        `resultReady` is a broadcast: a page that submits a command and then
        renders the next result it sees will happily render someone else's — a
        voice command, a reminder, another panel on the same page. The token
        travels in the result payload as `requestId`, so a caller can tell its
        own answer from the traffic. Callers that don't care ignore it, which
        is why every existing call site is unaffected.
        """
        self._last_request += 1
        return self._last_request

    # --- properties ----------------------------------------------------------

    def _get_busy(self) -> bool:
        return self._busy

    busy = Property(bool, _get_busy, notify=busyChanged)

    # --- slots ---------------------------------------------------------------

    @Slot(str, result=int)
    @guarded(default=0)
    def submit(self, text: str) -> int:
        """Run a typed command. Returns the request token, or 0 if not sent."""
        return self._run(text, InputMode.TEXT, confirmed=False)

    @Slot(str, result=int)
    @guarded(default=0)
    def submitVoice(self, text: str) -> int:
        """Run a spoken command. Identical pipeline, different provenance."""
        return self._run(text, InputMode.VOICE, confirmed=False)

    @Slot(str, result=int)
    @guarded(default=0)
    def submitFromVoice(self, text: str) -> int:
        """Entry point for the voice service.

        Identical to `submitVoice`; named separately so the call site in
        `stc.app` reads as the deliberate hand-off it is.
        """
        return self._run(text, InputMode.VOICE, confirmed=False)

    @Slot(str, str, result=int)
    @guarded(default=0)
    def submitFor(self, channel: str, text: str) -> int:
        """Run a typed command and remember it under `channel`.

        Identical pipeline to `submit`; the only difference is that the work is
        registered as a background job, so a page destroyed while it runs can
        find the result when it is rebuilt. Nothing about how the command is
        handled changes — a channel is bookkeeping, not privilege.
        """
        if self._channel_busy(channel):
            return 0
        return self._run(text, InputMode.TEXT, confirmed=False, channel=channel)

    @Slot(str, str, "QVariant", result=int)
    @guarded(default=0)
    def runActionFor(
        self, channel: str, action_name: str, entities: dict[str, Any] | None = None
    ) -> int:
        """`runAction`, registered under a channel."""
        if self._channel_busy(channel):
            return 0
        return self._run_action(action_name, entities, confirmed=False, channel=channel)

    @Slot(str, result="QVariant")
    @guarded(default={})
    def jobState(self, channel: str) -> dict[str, Any]:
        """What happened, or is happening, on `channel`.

        This is the whole of the "background work survives navigation"
        contract as the UI sees it: a page reads this when it is created and
        restores itself — still working, finished with this result, or nothing
        to show.
        """
        job = self._jobs.latest(channel) if self._jobs is not None else None
        if job is None:
            return {"exists": False, "busy": False, "requestId": 0, "result": None}
        state = job.to_dict()
        state["exists"] = True
        return state

    @Slot(str)
    @guarded
    def clearJob(self, channel: str) -> None:
        """Forget a finished job. A running one is left alone."""
        if self._jobs is not None:
            self._jobs.clear(channel)

    @Slot()
    @guarded
    def confirmPending(self) -> None:
        """Re-run the last command with the user's confirmation attached."""
        text = self._pending_confirmation
        mode = self._pending_mode
        self._pending_confirmation = ""
        if text:
            self._run(text, mode, confirmed=True)

    @Slot()
    @guarded
    def cancelPending(self) -> None:
        self._pending_confirmation = ""
        self.confirmationResolved.emit()

    @Property(bool, notify=confirmationNeeded)
    def hasPendingConfirmation(self) -> bool:
        return bool(self._pending_confirmation)

    @Slot(str, "QVariant", result=int)
    @Slot(str, "QVariant", bool, result=int)
    @guarded(default=0)
    def runAction(
        self,
        action_name: str,
        entities: dict[str, Any] | None = None,
        confirmed: bool = False,
    ) -> int:
        """Run an action the UI built directly (a palette row, a button).

        Still goes through validation — there is no privileged path.

        `confirmed` is for pages that show their own confirmation before
        calling: without it a destructive action would be refused here and then
        prompt a *second* time in the shell's dialog. It is a separate argument
        rather than an entity for the same reason it is everywhere else — an
        interpretation layer cannot reach it, and only a real UI callsite can
        pass it.
        """
        return self._run_action(action_name, entities, confirmed=confirmed)

    @Slot(result="QVariant")
    @guarded(default=[])
    def catalogue(self) -> list[dict[str, Any]]:
        """The supported command examples, for the assistant guide.

        Static data derived from the vocabulary, so it costs a list
        comprehension and is safe to call on the UI thread. It lives on this
        bridge rather than on `Data` because it describes commands, not
        records — and because the page that shows it runs them through the
        `submit` immediately above.
        """
        return catalogue()

    @Slot(result="QVariant")
    @guarded(default=[])
    def commandCategories(self) -> list[dict[str, Any]]:
        """Category names and counts for the guide's filter control."""
        return categories()

    @Slot(result="QVariant")
    @guarded(default=[])
    def capabilities(self) -> list[dict[str, Any]]:
        """Every dispatchable action with its real arguments.

        Generated from the vocabulary the dispatcher and validator use, so the
        Support page cannot advertise a command that does not exist or omit
        one that does. There is no second list to keep in step.
        """
        return capabilities()

    @Slot(result="QVariant")
    @guarded(default=[])
    def surfaces(self) -> list[dict[str, Any]]:
        """What the Assistant and the Chatbot can each do, with counts
        computed from the same registry."""
        return surfaces()

    @Slot(str, result="QVariant")
    @guarded
    def explain(self, text: str) -> dict[str, object]:
        """Dry-run interpretation, for the developer tools. Synchronous and
        cheap: it never invokes the model."""
        return self._router.explain(text)

    # --- internals -----------------------------------------------------------

    def _run_action(
        self,
        action_name: str,
        entities: dict[str, Any] | None,
        *,
        confirmed: bool,
        channel: str = "",
    ) -> int:
        action = parse_action(action_name)
        # QML hands a JavaScript object literal over as a QJSValue wrapper on
        # current PySide6, not as a dict. Unwrapping here is what keeps every
        # button that carries a payload working.
        payload = self.from_qml(entities) or {}
        if not isinstance(payload, dict):
            _log.warning("Ignored a non-object payload for %s: %r", action_name, type(payload))
            payload = {}
        intent = Intent.from_ui(action, **payload)
        request = self._next_request()
        job_id = self._start_job(channel, action_name, request, "")
        self._record("ASSISTANT_REQUEST", request=request, mode="ui", channel=channel or None)
        self._set_busy(True)
        future = self._workers.submit_io(
            self._router.handle_intent, intent, confirmed=bool(confirmed)
        )
        future.add_done_callback(
            lambda f: self.post(lambda: self._deliver(f, "", InputMode.UI, request, job_id))
        )
        return request

    def _run(
        self, text: str, mode: InputMode, *, confirmed: bool, channel: str = ""
    ) -> int:
        if not text.strip():
            return 0
        request = self._next_request()
        job_id = self._start_job(channel, "ask", request, text)
        self._record(
            "ASSISTANT_REQUEST", request=request, mode=mode.value, channel=channel or None
        )
        self._set_busy(True)
        future = self._workers.submit_io(
            self._router.handle_text, text, input_mode=mode, confirmed=confirmed
        )
        future.add_done_callback(
            lambda f: self.post(lambda: self._deliver(f, text, mode, request, job_id))
        )
        return request

    def _channel_busy(self, channel: str) -> bool:
        """One running job per channel, enforced here rather than trusted.

        The Assistant already refuses to ask twice while it is waiting, but
        that guard lives in a page that can be destroyed and rebuilt mid-flight
        — and two concurrent escalations would mean two model passes on a
        two-core machine, which is the one thing the heavy pool exists to
        prevent. Refusing costs a returned zero; not refusing costs the
        machine.
        """
        if not channel or self._jobs is None:
            return False
        if not self._jobs.has_running(channel):
            return False
        _log.info("Ignored a second submission on %s while one is running", channel)
        return True

    def _start_job(self, channel: str, label: str, request: int, text: str) -> int:
        """Register a channelled submission.

        Returns 0 when there is nothing to register against — an unchannelled
        call, or no registry. The submitted text rides in the job context,
        which is memory-only: the lifecycle log gets the channel and the label
        and nothing else.
        """
        if not channel or self._jobs is None:
            return 0
        job = self._jobs.start(channel, label, requestId=request, text=text)
        return job.id

    def _deliver(
        self,
        future: Future[CommandResult],
        original_text: str,
        mode: InputMode = InputMode.UI,
        request: int = 0,
        job_id: int = 0,
    ) -> None:
        """Publish a completed result. Always runs on the UI thread."""
        self._set_busy(False)
        try:
            result = future.result()
        except Exception:
            _log.exception("Command pipeline raised")
            if job_id and self._jobs is not None:
                self._jobs.fail(job_id, "pipeline error")
            self._record(
                "ASSISTANT_COMPLETE", request=request, ok=False, reason="pipeline error"
            )
            # Reported through `resultReady` alone, not also through
            # `messageReady`: the shell toasts a failed result as an error, and
            # emitting both would show the same sentence twice. A caller
            # waiting on this token would otherwise sit in its loading state
            # for ever, which is why the envelope carries the request id.
            self.resultReady.emit({
                "status": "failed", "message": "Something went wrong on my side.",
                "intent": None, "data": {}, "missing": [],
                "errorCode": "PIPELINE_ERROR", "ok": False, "requestId": request,
            })
            return

        payload = result.to_dict()
        payload["requestId"] = request
        # The action and the outcome, never the text. `source` is what makes
        # the deterministic-first claim auditable after the fact: a log full
        # of `source=deterministic` is the design working.
        self._record(
            "ASSISTANT_COMPLETE",
            request=request,
            ok=result.status.value == "ok",
            status=result.status.value,
            action=payload.get("intent"),
            source=(result.data or {}).get("source"),
            escalated=(result.data or {}).get("source") == "model",
        )
        # Settled before the signal goes out, so a page rebuilt by a listener
        # of `resultReady` cannot read a job that is still marked running.
        if job_id and self._jobs is not None:
            self._jobs.complete(job_id, payload)
        # Emitted before the confirm/cancel branches below, both of which
        # return early. Without this a caller that submitted "yes" would never
        # see its token resolve and would wait in its loading state for ever.
        # Every submission now resolves exactly once, whatever it turned out
        # to be.
        self.resultReady.emit(payload)

        # A spoken "yes" or "cancel" answers a pending confirmation. Both are
        # deterministic-only actions (never model-emitted), so this cannot be
        # triggered by an ambiguous sentence the model guessed at.
        if result.data.get("confirm"):
            pending, self._pending_confirmation = self._pending_confirmation, ""
            if pending:
                self._run(pending, self._pending_mode, confirmed=True)
            else:
                self.messageReady.emit("There's nothing waiting to be confirmed.")
            return

        if result.data.get("cancelled") and self._pending_confirmation:
            self._pending_confirmation = ""
            self.confirmationResolved.emit()
            self.messageReady.emit(result.message or "Cancelled.")
            return

        if result.message:
            self.messageReady.emit(result.message)
            self._maybe_speak(result.message, mode)

        if result.error_code == "CONFIRMATION_REQUIRED":
            self._pending_confirmation = original_text
            self._pending_mode = mode
            self.confirmationNeeded.emit(result.message, original_text)
            self._maybe_speak(result.message, mode)
            return

        # Any other outcome ends a pending confirmation: the user moved on.
        if self._pending_confirmation:
            self._pending_confirmation = ""
            self.confirmationResolved.emit()

        if result.missing:
            self.inputNeeded.emit(result.message, result.missing)

        target = result.data.get("navigate")
        if target:
            self.navigationRequested.emit(str(target), payload.get("data"))

    def _record(self, event: str, **fields: object) -> None:
        """Write one lifecycle line, if there is a log to write to."""
        if self._lifecycle is None:
            return
        self._lifecycle.record(event, **fields)

    def _set_busy(self, busy: bool) -> None:
        if busy == self._busy:
            return
        self._busy = busy
        self.busyChanged.emit(busy)

    def _maybe_speak(self, message: str, mode: InputMode) -> None:
        """Speak a reply only when the command was spoken.

        Reading every typed confirmation aloud would be intrusive; staying
        silent after a voice command would be broken.
        """
        if mode is InputMode.VOICE and message:
            self.spokenReplyRequested.emit(message)
