"""Background job tracking.

A job here is one unit of user-requested work that outlives the UI that asked
for it. That is the whole reason this registry exists: the Assistant page is a
QML item with a lifetime measured in seconds, while the inference it starts can
run for the better part of a minute. Navigating away destroys the page — it
must not touch the work, and when the page comes back it must be able to find
out what happened.

So the *state of the work* lives here, at application level, and the page reads
it. Nothing in this module knows what a page is.

Two invariants:

* **A job is never cancelled because its page went away.** `cancel` exists for
  shutdown and for an explicit user action, and for nothing else.
* **The registry writes no user content to the log.** The submitted text is
  kept in memory so the page can restore its input box; it never reaches the
  lifecycle log.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from stc.core.logging_setup import get_logger
from stc.runtime.lifecycle_log import LifecycleLog

_log = get_logger("runtime.jobs")

FINISHED_KEPT = 24
"""Completed jobs retained for the pages that may come back and ask."""


class JobState(str, Enum):
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(slots=True)
class Job:
    """One background unit of work, and whatever it produced."""

    id: int
    channel: str
    """Who asked — "assistant.ask", "assistant.web". At most one job per
    channel runs at a time; `CommandBridge` turns a second submission away
    rather than queueing it, so a rebuilt page cannot start a duplicate."""

    label: str
    state: JobState = JobState.RUNNING
    started_at: float = field(default_factory=time.monotonic)
    finished_at: float | None = None
    result: dict[str, Any] | None = None
    error: str = ""
    context: dict[str, Any] = field(default_factory=dict)
    """Whatever the caller needs to restore its view — including the text the
    user typed. In memory only; never logged."""

    @property
    def running(self) -> bool:
        return self.state is JobState.RUNNING

    @property
    def duration_ms(self) -> int:
        end = self.finished_at if self.finished_at is not None else time.monotonic()
        return int((end - self.started_at) * 1000)

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "id": self.id,
            "channel": self.channel,
            "label": self.label,
            "state": self.state.value,
            "busy": self.running,
            "durationMs": self.duration_ms,
            "result": self.result,
            "error": self.error,
        }
        payload.update(self.context)
        return payload


class BackgroundJobRegistry:
    """Thread-safe record of what is running and what has just finished."""

    def __init__(self, lifecycle: LifecycleLog | None = None) -> None:
        self._lifecycle = lifecycle
        self._lock = threading.RLock()
        self._jobs: dict[int, Job] = {}
        self._by_channel: dict[str, int] = {}
        self._next_id = 0
        self._announced: set[int] = set()

    # --- writing -------------------------------------------------------------

    def start(self, channel: str, label: str = "", **context: Any) -> Job:
        with self._lock:
            self._next_id += 1
            job = Job(
                id=self._next_id,
                channel=channel,
                label=label or channel,
                context=context,
            )
            self._jobs[job.id] = job
            self._by_channel[channel] = job.id
            self._prune()
        self._record("JOB_START", job)
        return job

    def complete(self, job_id: int, result: dict[str, Any] | None = None) -> None:
        job = self._finish(job_id, JobState.COMPLETE)
        if job is None:
            return
        with self._lock:
            job.result = result
        self._record("JOB_COMPLETE", job)

    def fail(self, job_id: int, error: str = "") -> None:
        job = self._finish(job_id, JobState.FAILED)
        if job is None:
            return
        with self._lock:
            job.error = error
        self._record("JOB_FAILED", job, reason=error or None)

    def cancel(self, job_id: int, reason: str = "") -> None:
        """Only for shutdown or a deliberate user cancellation."""
        job = self._finish(job_id, JobState.CANCELLED)
        if job is not None:
            self._record("JOB_CANCELLED", job, reason=reason or None)

    def cancel_all(self, reason: str = "shutdown") -> int:
        with self._lock:
            running = [job.id for job in self._jobs.values() if job.running]
        for job_id in running:
            self.cancel(job_id, reason)
        return len(running)

    def _finish(self, job_id: int, state: JobState) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or not job.running:
                return None
            job.state = state
            job.finished_at = time.monotonic()
            # The channel keeps pointing at the finished job on purpose: the
            # page that comes back needs to find the result, and only the
            # running flag has changed.
            return job

    # --- reading -------------------------------------------------------------

    def latest(self, channel: str) -> Job | None:
        with self._lock:
            job_id = self._by_channel.get(channel)
            return self._jobs.get(job_id) if job_id is not None else None

    def get(self, job_id: int) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def running(self) -> list[Job]:
        with self._lock:
            return [job for job in self._jobs.values() if job.running]

    def running_count(self) -> int:
        return len(self.running())

    def has_running(self, channel: str = "") -> bool:
        if not channel:
            return self.running_count() > 0
        job = self.latest(channel)
        return job is not None and job.running

    def clear(self, channel: str) -> None:
        """Forget a *finished* job for a channel.

        A running one is untouched: clearing a view must never lose track of
        live work.
        """
        with self._lock:
            job_id = self._by_channel.get(channel)
            job = self._jobs.get(job_id) if job_id is not None else None
            if job is not None and not job.running:
                self._by_channel.pop(channel, None)
                self._jobs.pop(job.id, None)
                self._announced.discard(job.id)

    def heartbeat(self, older_than_ms: int = 5000) -> list[Job]:
        """Log JOB_RUNNING once for jobs that have outlived their page.

        Called from the housekeeping tick. A long job should leave a trace
        while it is still running, not only when it ends — otherwise a job
        that never finishes is invisible in the log.
        """
        traced = []
        for job in self.running():
            if job.duration_ms < older_than_ms:
                continue
            with self._lock:
                if job.id in self._announced:
                    continue
                self._announced.add(job.id)
            self._record("JOB_RUNNING", job)
            traced.append(job)
        return traced

    def status(self) -> dict[str, Any]:
        with self._lock:
            jobs = list(self._jobs.values())
        return {
            "running": [job.to_dict() for job in jobs if job.running],
            "runningCount": sum(1 for job in jobs if job.running),
            "tracked": len(jobs),
        }

    # --- internals -----------------------------------------------------------

    def _prune(self) -> None:
        """Keep the finished tail bounded; never drop a running job."""
        finished = sorted(
            (job for job in self._jobs.values() if not job.running),
            key=lambda job: job.finished_at or 0.0,
        )
        for job in finished[: max(0, len(finished) - FINISHED_KEPT)]:
            self._jobs.pop(job.id, None)
            self._announced.discard(job.id)
            if self._by_channel.get(job.channel) == job.id:
                self._by_channel.pop(job.channel, None)

    def _record(self, event: str, job: Job, reason: str | None = None) -> None:
        _log.debug("%s %s (%s)", event, job.channel, job.state.value)
        if self._lifecycle is None:
            return
        self._lifecycle.record(
            event,
            job=job.id,
            channel=job.channel,
            label=job.label,
            state=job.state.value,
            durationMs=job.duration_ms,
            reason=reason,
        )
