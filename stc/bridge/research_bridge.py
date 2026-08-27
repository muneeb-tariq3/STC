"""The Search page's entry point for QML.

Two jobs, and no third: run a search **off the UI thread**, and marshal what
comes back onto it. Everything about how a search works lives below this line;
everything about how it looks lives above it.

The page is disposable and the search is not. A submission is registered as an
application-level background job on one channel, so navigating away destroys
the page while the search carries on — and when the page is rebuilt it asks
`jobState()` what happened while it was gone: still running, finished with
this result, or nothing to show. That is the same contract the Assistant and
the Chatbot pages already keep, and it is why there is a `restore()` in the
QML and no attempt anywhere to keep the page alive.

One channel, deliberately. Web and Deep are two modes of one search, not two
searches, and a second submission while one is running is refused rather than
queued: the second would share the same browser, the same two cores and the
same bandwidth as the first, and both would be slower than either alone.
"""

from __future__ import annotations

from concurrent.futures import Future
from typing import Any

from PySide6.QtCore import Property, Signal, Slot
from PySide6.QtGui import QGuiApplication

from stc.bridge.base import BridgeObject, guarded
from stc.core.logging_setup import get_logger
from stc.core.workers import WorkerPool
from stc.research.models import SearchMode, SearchOutcome, SearchProgress
from stc.runtime.jobs import BackgroundJobRegistry
from stc.runtime.lifecycle_log import LifecycleLog
from stc.services.research_service import ResearchService

_log = get_logger("bridge.research")

CHANNEL = "research.search"
"""The one channel this bridge owns — see the module docstring."""

MAX_QUERY_CHARS = 240


class ResearchBridge(BridgeObject):
    busyChanged = Signal(bool)
    progressChanged = Signal("QVariant")
    """One status line: stage, message, mode. Emitted as the search moves."""

    resultsReady = Signal("QVariant")
    """The whole outcome — results, findings, source states, statistics."""

    searchCleared = Signal()

    def __init__(
        self,
        research: ResearchService,
        workers: WorkerPool,
        jobs: BackgroundJobRegistry | None = None,
        lifecycle: LifecycleLog | None = None,
    ) -> None:
        super().__init__()
        self._research = research
        self._workers = workers
        self._jobs = jobs
        self._lifecycle = lifecycle
        self._busy = False
        self._last_request = 0
        self._progress: dict[str, Any] = {}

    # --- properties ----------------------------------------------------------

    def _get_busy(self) -> bool:
        return self._busy

    busy = Property(bool, _get_busy, notify=busyChanged)

    # --- slots ---------------------------------------------------------------

    @Slot(str, str, result=int)
    @Slot(str, str, bool, result=int)
    @guarded(default=0)
    def search(self, query: str, mode: str = "web", refresh: bool = False) -> int:
        """Start a search. Returns a request token, or 0 if nothing started.

        Zero means one of two ordinary things — an empty box, or a search
        already in flight — and the page treats both the same way: it stays as
        it is. Neither is an error and nothing is shown for it.
        """
        text = (query or "").strip()[:MAX_QUERY_CHARS]
        if not text:
            return 0
        try:
            chosen = SearchMode(mode or "web")
        except ValueError:
            _log.warning("Ignored a search in unknown mode %r", mode)
            return 0

        if self._jobs is not None and self._jobs.has_running(CHANNEL):
            _log.info("Ignored a second search while one is running")
            return 0

        self._last_request += 1
        request = self._last_request

        job_id = 0
        if self._jobs is not None:
            # The query rides in the job context so a rebuilt page can put it
            # back in the box. In memory only: the lifecycle log gets a hash.
            job = self._jobs.start(
                CHANNEL, f"search-{chosen.value}",
                requestId=request, text=text, mode=chosen.value,
            )
            job_id = job.id

        self._set_busy(True)
        self._publish_progress(SearchProgress(
            stage="starting",
            message="Starting Deep Search…" if chosen is SearchMode.DEEP else "Searching…",
            mode=chosen,
        ))

        # I/O, not heavy: a search is almost entirely waiting on the network,
        # and the heavy pool's single worker is reserved for inference.
        future = self._workers.submit_io(
            self._research.search,
            text,
            chosen,
            progress=self._on_progress,
            refresh=bool(refresh),
        )
        future.add_done_callback(
            lambda done: self.post(lambda: self._deliver(done, request, job_id))
        )
        return request

    @Slot(str, str, result=int)
    @guarded(default=0)
    def refresh(self, query: str, mode: str = "web") -> int:
        """Search again, ignoring anything cached for this query."""
        return self.search(query, mode, True)

    @Slot(result=bool)
    @guarded(default=False)
    def cancel(self) -> bool:
        """Stop the running search. The partial result is still delivered."""
        return self._research.cancel()

    @Slot()
    @guarded
    def clear(self) -> None:
        """Forget the finished search. A running one is left alone."""
        if self._jobs is not None:
            self._jobs.clear(CHANNEL)
        self._progress = {}
        self.searchCleared.emit()

    @Slot(result="QVariant")
    @guarded(default={})
    def jobState(self) -> dict[str, Any]:
        """What is happening, or happened, on this bridge's channel."""
        job = self._jobs.latest(CHANNEL) if self._jobs is not None else None
        if job is None:
            return {"exists": False, "busy": False, "requestId": 0, "result": None}
        state = job.to_dict()
        state["exists"] = True
        state["progress"] = dict(self._progress)
        return state

    @Slot(result="QVariant")
    @guarded(default={})
    def status(self) -> dict[str, Any]:
        """Browser, providers, sources, cache and limits. No user content."""
        return self._research.status()

    @Slot(result="QVariant")
    @guarded(default={})
    def progressState(self) -> dict[str, Any]:
        return dict(self._progress)

    @Slot(str, result=bool)
    @guarded(default=False)
    def copyToClipboard(self, text: str) -> bool:
        """Put text on the clipboard — Copy URL and Copy Result.

        On this bridge rather than on `Commands` because copying is not an
        action: it changes nothing, it is not logged to activity, and it must
        not go through a pipeline that could interpret the text it is handed.
        """
        payload = (text or "").strip()
        if not payload:
            return False
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:  # pragma: no cover - no display
            return False
        clipboard.setText(payload)
        return True

    @Slot()
    @guarded
    def clearCache(self) -> None:
        self._research.clear_cache()

    @Slot(result=bool)
    @guarded(default=False)
    def releaseBrowser(self) -> bool:
        """Close the guest browser now. Refused while a search is using it."""
        return self._research.release(reason="requested from the page")

    # --- internals -----------------------------------------------------------

    def _on_progress(self, progress: SearchProgress) -> None:
        """Called on the worker thread; hop to the UI thread before emitting."""
        payload = progress.to_dict()
        self.post(lambda: self._publish_progress_payload(payload))

    def _publish_progress(self, progress: SearchProgress) -> None:
        self._publish_progress_payload(progress.to_dict())

    def _publish_progress_payload(self, payload: dict[str, Any]) -> None:
        self._progress = payload
        self.progressChanged.emit(payload)

    def _deliver(self, future: Future[SearchOutcome], request: int, job_id: int) -> None:
        """Publish a finished search. Always on the UI thread."""
        self._set_busy(False)
        try:
            outcome = future.result()
        except Exception:
            _log.exception("Search pipeline raised")
            if job_id and self._jobs is not None:
                self._jobs.fail(job_id, "search error")
            payload = {
                "mode": "web", "query": "", "results": [], "findings": [],
                "sources": [], "stats": {}, "resultCount": 0, "findingCount": 0,
                "partial": False, "cancelled": False, "ok": False,
                "error": "Something went wrong on my side.", "requestId": request,
            }
            self.resultsReady.emit(payload)
            return

        payload = outcome.to_dict()
        payload["requestId"] = request
        # Settled before the signal, so a page rebuilt by a listener cannot
        # read a job that is still marked running.
        if job_id and self._jobs is not None:
            if outcome.error and not outcome.results:
                self._jobs.fail(job_id, outcome.error[:80])
                # The registry keeps a failed job's result too, so the page can
                # show what went wrong rather than an empty state.
                job = self._jobs.get(job_id)
                if job is not None:
                    job.result = payload
            else:
                self._jobs.complete(job_id, payload)

        self.resultsReady.emit(payload)

    def _set_busy(self, busy: bool) -> None:
        if busy == self._busy:
            return
        self._busy = busy
        self.busyChanged.emit(busy)
