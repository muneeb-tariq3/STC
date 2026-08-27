"""The conversation entry point for QML.

The counterpart of `CommandBridge`, and deliberately not a mode of it. That
bridge submits text to the action pipeline; this one submits text to a model
that can only answer. Keeping them apart is what makes "the Chatbot cannot run
anything" a statement about the wiring rather than about a flag: there is no
route from this file to the dispatcher, and nothing here constructs an
`Intent`.

Everything else is the same discipline as the command bridge. Inference runs on
the heavy worker, never the UI thread; the result is marshalled back with
`post`; and a submission is registered as an application-level background job,
so navigating away mid-answer destroys the page and not the work.

The Chatbot carries out actions, and this bridge is not where that is decided.
`ChatService` runs the local NLP layers, and only a resolution confident enough
for the action's risk is executed — through the router, the validator and the
dispatcher, exactly as the Assistant's would be. Anything short of that comes
back as a question with a pending action attached, and `confirm()` is the user
answering it. STC never crosses that line on the user's behalf.
"""

from __future__ import annotations

from concurrent.futures import Future
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from stc.bridge.base import BridgeObject, guarded
from stc.core.events import Event, EventBus, EventMessage
from stc.core.logging_setup import get_logger
from stc.core.workers import WorkerPool
from stc.intelligence.model_registry import ModelRole
from stc.runtime.jobs import BackgroundJobRegistry
from stc.runtime.lifecycle_log import LifecycleLog
from stc.services.chat_service import ChatReply, ChatService

_log = get_logger("bridge.chat")

CHANNEL = "chatbot.reply"
"""The one channel this bridge owns. At most one reply is in flight; a second
submission is refused rather than queued, for the same reason the Assistant
refuses one — two conversational passes at once on two cores is not twice the
throughput, it is two slow answers."""


class ChatBridge(BridgeObject):
    busyChanged = Signal(bool)
    replyReady = Signal("QVariant")
    """One answer envelope: text, hand-off, duration, request id."""

    statusChanged = Signal("QVariant")
    historyCleared = Signal()

    def __init__(
        self,
        chat: ChatService,
        workers: WorkerPool,
        jobs: BackgroundJobRegistry | None = None,
        lifecycle: LifecycleLog | None = None,
        events: EventBus | None = None,
    ) -> None:
        super().__init__()
        self._chat = chat
        self._workers = workers
        self._jobs = jobs
        self._lifecycle = lifecycle
        self._busy = False
        self._last_request = 0

        # The page shows "ready" or "nothing is loaded yet", and it must learn
        # which from the model rather than by asking on a timer. Only this
        # role's events are relayed: the Assistant's model loading says
        # nothing about this one, and on ordinary hardware it in fact means
        # this one has just been released.
        if events is not None:
            for event in (Event.MODEL_LOADING, Event.MODEL_READY,
                          Event.MODEL_UNLOADED, Event.MODEL_FAILED):
                events.subscribe(event, self._on_model_event)

    # --- properties ----------------------------------------------------------

    def _get_busy(self) -> bool:
        return self._busy

    busy = Property(bool, _get_busy, notify=busyChanged)

    # --- slots ---------------------------------------------------------------

    @Slot(str, result=int)
    @guarded(default=0)
    def send(self, message: str) -> int:
        """Ask for an answer. Returns a request token, or 0 if not sent.

        Zero means one of two ordinary things — an empty box, or a reply
        already in flight — and the page treats both the same way: it stays as
        it is. It is not an error and nothing is shown for it.
        """
        text = message.strip()
        if not text:
            return 0
        if self._jobs is not None and self._jobs.has_running(CHANNEL):
            _log.info("Ignored a second message while one is being answered")
            return 0

        self._last_request += 1
        request = self._last_request

        job_id = 0
        if self._jobs is not None:
            # The message rides in the job context so a rebuilt page can put
            # it back in the box. In memory only — `BackgroundJobRegistry`
            # logs the channel and the label and never the text.
            job = self._jobs.start(CHANNEL, "chat", requestId=request, text=text)
            job_id = job.id

        self._record("CHAT_START", request=request)
        self._set_busy(True)
        # Heavy, not I/O: a conversational generation is seconds of CPU, and
        # the heavy pool's single worker is what stops it overlapping with an
        # Assistant escalation on a two-core machine.
        future = self._workers.submit_heavy(self._chat.reply, text)
        future.add_done_callback(
            lambda f: self.post(lambda: self._deliver(f, request, job_id))
        )
        return request

    @Slot(result="QVariant")
    @guarded(default=[])
    def history(self) -> list[dict[str, str]]:
        """The conversation so far, for a page being rebuilt after navigation."""
        return self._chat.history()

    @Slot()
    @guarded
    def clear(self) -> None:
        """Forget the conversation.

        The model is not unloaded here. Clearing the transcript is a display
        decision and the user very often types again immediately; paying a
        reload for that would be the wrong trade. Idleness and page changes
        release it soon enough.
        """
        self._chat.clear()
        if self._jobs is not None:
            self._jobs.clear(CHANNEL)
        self.historyCleared.emit()

    @Slot(result="QVariant")
    @guarded(default={})
    def jobState(self) -> dict[str, Any]:
        """What is happening, or happened, on this bridge's channel."""
        job = self._jobs.latest(CHANNEL) if self._jobs is not None else None
        if job is None:
            return {"exists": False, "busy": False, "requestId": 0, "result": None}
        state = job.to_dict()
        state["exists"] = True
        return state

    @Slot(result="QVariant")
    @guarded(default={})
    def status(self) -> dict[str, Any]:
        """Anonymous state for the page: ready, loading, installed, enabled."""
        return self._chat.status()

    @Slot(result="QVariant")
    @guarded(default=[])
    def personas(self) -> list[dict[str, Any]]:
        """Titan Fast and Titan Ultra, for the page's switch -- labels only.

        No model id, filename or quantisation crosses this boundary; that is
        what `ModelManager.status()` already withholds, and this list is
        built from the same discipline rather than a second copy of it.
        """
        current = self._chat.persona()
        return [
            {
                "id": "fast",
                "label": "Titan Fast",
                "description": "Quick answers and everyday actions.",
                "current": current == "fast",
            },
            {
                "id": "ultra",
                "label": "Titan Ultra",
                "description": "Deeper reasoning, planning and code.",
                "current": current == "ultra",
            },
        ]

    @Slot(str, result=bool)
    @guarded(default=False)
    def setPersona(self, persona: str) -> bool:
        """Switch which model answers as Titan.

        Refused while a reply is in flight -- `ChatService.set_persona`
        enforces that by refusing to switch a model mid-generation, the same
        rule that governs every other model change in STC. The page finds out
        it did not take by comparing `status()` before and after; the return
        value is the immediate, best-effort answer for a UI that wants to
        show a toast without waiting on that.
        """
        if self._busy:
            return False
        switched = self._chat.set_persona(persona)
        if switched:
            self.statusChanged.emit(self._chat.status())
        return switched

    @Slot(str, result="QVariant")
    @guarded
    def previewHandoff(self, message: str) -> dict[str, Any] | None:
        """Would this message be an instruction?

        Deterministic and model-free, so the page may call it as the user
        types. It answers a question and starts nothing.
        """
        handoff = self._chat.detect_handoff(message)
        return handoff.to_dict() if handoff else None

    @Slot(str, result="QVariant")
    @guarded(default={})
    def preview(self, message: str) -> dict[str, Any]:
        """What the local layers make of a message: action, confidence, layer.

        Used by the diagnostics strip on the Chatbot page, and by anyone
        wanting to see the deterministic-first design actually holding. Never
        touches the model.
        """
        return self._chat.preview(message)

    @Slot(result=int)
    @guarded(default=0)
    def confirm(self) -> int:
        """Run the action the Chatbot asked about.

        The reply that produced the question left the action pending in the
        service; this says yes to it. It goes through the executor with
        `confirmed=True`, which is the only way a destructive action ever
        runs -- the validator refuses one otherwise, whatever the confidence.
        """
        if self._jobs is not None and self._jobs.has_running(CHANNEL):
            return 0
        self._last_request += 1
        request = self._last_request

        job_id = 0
        if self._jobs is not None:
            job = self._jobs.start(CHANNEL, "chat-confirm", requestId=request, text="")
            job_id = job.id

        self._record("CHAT_CONFIRM", request=request)
        self._set_busy(True)
        # `confirmed` is keyword-only, so it cannot be passed positionally
        # through the pool's *args -- and passing it positionally would have
        # bound it to `message` and confirmed nothing.
        future = self._workers.submit_heavy(
            lambda: self._chat.reply("yes", confirmed=True)
        )
        future.add_done_callback(
            lambda f: self.post(lambda: self._deliver(f, request, job_id))
        )
        return request

    # --- internals -----------------------------------------------------------

    def _deliver(self, future: Future[ChatReply], request: int, job_id: int) -> None:
        """Publish an answer. Always on the UI thread."""
        self._set_busy(False)
        try:
            reply = future.result()
        except Exception:
            _log.exception("Chat pipeline raised")
            if job_id and self._jobs is not None:
                self._jobs.fail(job_id, "chat error")
            self._record("CHAT_END", request=request, ok=False, reason="pipeline error")
            self.replyReady.emit({
                "text": "Something went wrong on my side.",
                "handoff": None, "durationMs": 0, "truncated": False,
                "error": "pipeline", "ok": False, "requestId": request,
            })
            return

        payload = reply.to_dict()
        payload["requestId"] = request
        # Settled before the signal, so a page rebuilt by a listener cannot
        # read a job that is still marked running.
        if job_id and self._jobs is not None:
            self._jobs.complete(job_id, payload)

        # Shape and outcome only. The message and the answer stay in memory:
        # a chat log written by default would be the most sensitive file STC
        # produces. `source` is what makes the deterministic-first claim
        # auditable -- a log full of source=retrieval and source=nlp is the
        # design working, and source=model on every line is not.
        self._record(
            "CHAT_END", request=request, ok=not reply.error,
            durationMs=reply.duration_ms, reason=reply.error or None,
            source=reply.source, usedModel=reply.used_model,
            action=reply.action or None, handoff=bool(reply.handoff),
        )
        # The hand-off travels inside the reply envelope rather than on a
        # signal of its own. One signal, one answer: a second signal would let
        # a page render a suggestion for a reply it had decided to ignore.
        self.replyReady.emit(payload)

    def _set_busy(self, busy: bool) -> None:
        if busy == self._busy:
            return
        self._busy = busy
        self.busyChanged.emit(busy)

    def _on_model_event(self, message: EventMessage) -> None:
        """Relay this role's model state to the page. Arrives on any thread."""
        if str(message.payload.get("role", "")) != ModelRole.CHATBOT.value:
            return
        self.post(lambda: self.statusChanged.emit(self._chat.status()))

    def _record(self, event: str, **fields: Any) -> None:
        """Write a lifecycle line. Never the message, never the answer.

        A chat log that recorded what was said would be the single most
        sensitive file STC writes, and it would be written by default. So the
        record carries a request number, a duration and an outcome — enough to
        answer "did it work and how long did it take", and nothing that would
        matter if the file were shared.
        """
        if self._lifecycle is None:
            return
        self._lifecycle.record(event, channel=CHANNEL, **fields)
