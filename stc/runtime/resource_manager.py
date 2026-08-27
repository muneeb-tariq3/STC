"""The central resource manager.

One object owns the answers to "what is resident, what is running, and how much
is that costing" — page lifecycle, model lifecycle, background jobs, memory
level and the lifecycle log. Pages and services ask *it*; none of them measures
memory or decides to release anything on its own. That is the point: a dozen
independent memory managers is how an application ends up with a dozen
different ideas of how much memory it is using.

Two boundaries keep this module honest:

* **It measures; it does not guess.** Every number written to the lifecycle log
  comes from `ResourceMonitor`, which reads the process's RSS through psutil.
  There is no synthetic figure anywhere in this file.
* **It imports nothing above `stc.runtime`.** The model, the QML engine and the
  services it releases are reached through callbacks registered by `stc.app`.
  So this module can be exercised whole, with no Qt and no model present.

The thresholds are the product's, expressed against STC's *own* resident set:

    NORMAL     < 2.5 GB
    WARNING    2.5 - 2.8 GB    release caches
    CRITICAL   2.8 - 3.0 GB    release caches, unload the model when idle
    HARD LIMIT >= 3.0 GB       everything, and a log line saying so

A release never touches running work. A job whose page has gone is still the
user's work, and the one thing this manager will not trade for memory.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from stc.core.config import ResourceConfig
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.runtime.jobs import BackgroundJobRegistry
from stc.runtime.lifecycle_log import LifecycleLog
from stc.runtime.monitor import ResourceMonitor, ResourceSnapshot
from stc.runtime.policy import ResourcePolicy

_log = get_logger("runtime.manager")

RELIEF_INTERVAL_SECONDS = 30.0
"""Minimum gap between two runs of the same release hook while the level
stays put. Without it a sustained CRITICAL would re-run every hook on every
tick, which costs more than it recovers."""


class MemoryLevel(str, Enum):
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"
    HARD_LIMIT = "hard_limit"

    @property
    def rank(self) -> int:
        return _LEVEL_RANK[self]


_LEVEL_RANK = {
    MemoryLevel.NORMAL: 0,
    MemoryLevel.WARNING: 1,
    MemoryLevel.CRITICAL: 2,
    MemoryLevel.HARD_LIMIT: 3,
}


@dataclass(slots=True)
class ReleaseHook:
    """Something that can be given up under pressure."""

    name: str
    action: Callable[[], None]
    level: MemoryLevel
    last_run: float = 0.0


class ResourceManager:
    """Page lifecycle, model lifecycle, memory level, and the log of all three."""

    def __init__(
        self,
        monitor: ResourceMonitor,
        policy: ResourcePolicy,
        config: ResourceConfig,
        lifecycle: LifecycleLog,
        jobs: BackgroundJobRegistry,
        events: EventBus | None = None,
        defer: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        self._monitor = monitor
        self._policy = policy
        self._config = config
        self._log = lifecycle
        self._jobs = jobs
        self._events = events
        # How the "after" measurement is taken. `stc.app` injects a short Qt
        # timer, because memory freed by a destroyed QML page comes back on
        # the event loop's next pass, not at the instant of the call — reading
        # RSS immediately would report a fall that has not happened yet. The
        # default (measure now) keeps the class usable with no Qt present.
        self._defer = defer or (lambda fn: fn())

        self._lock = threading.RLock()
        self._level = MemoryLevel.NORMAL
        self._active_page = ""
        self._releases: list[ReleaseHook] = []
        self._transition_before: ResourceSnapshot | None = None
        self._transition_started: float | None = None
        self._peak_process_mb = 0.0

    # --- pages ---------------------------------------------------------------

    def begin_transition(self, from_page: str, to_page: str) -> None:
        """Called before the page swap, to take the honest "before" reading.

        Navigation is the only thing that changes which page is resident, and
        it always goes through `NavigationBridge.navigate`, so this is the one
        place where a measurement can be taken while the outgoing page is
        still in memory.
        """
        with self._lock:
            self._transition_before = self._monitor.sample(force=True)
            self._transition_started = time.monotonic()
        _log.debug("Page transition %s -> %s", from_page or "(none)", to_page)

    def note_page_unload(self, page_id: str, reason: str = "navigation") -> None:
        """Record that a page's QML item has been released.

        The duration is teardown time — from the navigation request to the
        item being let go — for the same reason the load duration is measured
        from the request: it is the only span with two honest endpoints.
        """
        before = self._take_before()
        with self._lock:
            started = self._transition_started
            if self._active_page == page_id:
                self._active_page = ""
        duration_ms = int((time.monotonic() - started) * 1000) if started else 0
        self._emit("PAGE_UNLOAD", page_id, reason, before, duration_ms=duration_ms)

    def note_page_load(
        self, page_id: str, reason: str = "navigation", duration_ms: int = 0
    ) -> None:
        """Record that a page's QML item is on screen.

        The duration is taken from the navigation request rather than from
        QML when QML reports nothing useful — which is most of the time, and
        for a reason worth knowing: `Loader` emits `sourceChanged` *after* it
        has loaded a cached component, so a handler that starts its clock
        there measures zero. Time from "the user asked" to "the page is
        there" is the number that means something anyway.
        """
        before = self._take_before()
        with self._lock:
            pending = self._transition_before is not None
            started = self._transition_started
            self._active_page = page_id
            self._transition_before = None
            self._transition_started = None

        # The manager's own measurement wins whenever there is one: QML can
        # only report the time since `sourceChanged`, which for a cached
        # component is after the work has already happened.
        if started is not None:
            duration_ms = int((time.monotonic() - started) * 1000)
        self._emit(
            "PAGE_LOAD",
            page_id,
            reason if pending else "startup",
            before,
            duration_ms=max(0, duration_ms),
        )

    @property
    def active_page(self) -> str:
        """The one page that is resident. Empty between unload and load."""
        return self._active_page

    # --- model ---------------------------------------------------------------

    def note_model_event(self, event: str, **fields: Any) -> None:
        """Record a model lifecycle event.

        Called by the model manager (which may import this layer) rather than
        the other way round, so nothing here needs to know llama.cpp exists.
        """
        snapshot = self._monitor.sample(force=True)
        self._log.record(
            event,
            processRamMb=round(snapshot.process_ram_mb, 1),
            availableRamMb=snapshot.available_ram_mb,
            level=self._level.value,
            **fields,
        )
        self._remember_peak(snapshot)

    # --- releases ------------------------------------------------------------

    def register_release(
        self, name: str, action: Callable[[], None], level: MemoryLevel = MemoryLevel.WARNING
    ) -> None:
        """Register something that may be given up at `level` or above."""
        with self._lock:
            self._releases.append(ReleaseHook(name=name, action=action, level=level))

    # --- the tick ------------------------------------------------------------

    def evaluate(self, force: bool = False) -> MemoryLevel:
        """Sample, classify, and relieve pressure if there is any.

        Cheap and tolerant of failure: it runs on the UI thread from the
        housekeeping timer, so nothing here may block.
        """
        snapshot = self._monitor.sample(force=force)
        self._remember_peak(snapshot)
        level = self.classify(snapshot)

        with self._lock:
            previous = self._level
            self._level = level
            rose = level.rank > previous.rank

        if level is not previous:
            self._log.record(
                "MEMORY_LEVEL",
                level=level.value,
                previous=previous.value,
                processRamMb=round(snapshot.process_ram_mb, 1),
                availableRamMb=snapshot.available_ram_mb,
                page=self._active_page or None,
                jobs=self._jobs.running_count(),
            )
            _log.info(
                "Memory level %s -> %s (STC %.0f MB, %d MB free)",
                previous.value, level.value,
                snapshot.process_ram_mb, snapshot.available_ram_mb,
            )
            if self._events is not None:
                self._events.publish(
                    Event.MEMORY_LEVEL_CHANGED, source="resource_manager",
                    level=level.value, processRamMb=round(snapshot.process_ram_mb, 1),
                )

        self._jobs.heartbeat()

        if level is not MemoryLevel.NORMAL:
            self._relieve(level, force=rose)
        return level

    def classify(self, snapshot: ResourceSnapshot | None = None) -> MemoryLevel:
        """Map a measured process footprint onto the product's thresholds."""
        snapshot = snapshot or self._monitor.sample()
        if not snapshot.valid:
            # No measurement: assume the best about our own footprint and let
            # `ResourcePolicy` be the conservative one about the machine's.
            return MemoryLevel.NORMAL

        process_mb = snapshot.process_ram_mb
        if process_mb >= self._config.process_hard_limit_mb:
            return MemoryLevel.HARD_LIMIT
        if process_mb >= self._config.process_critical_mb:
            return MemoryLevel.CRITICAL
        if process_mb >= self._config.process_warning_mb:
            return MemoryLevel.WARNING
        return MemoryLevel.NORMAL

    def _relieve(self, level: MemoryLevel, force: bool) -> None:
        now = time.monotonic()
        with self._lock:
            due = [
                hook for hook in self._releases
                if hook.level.rank <= level.rank
                and (force or now - hook.last_run >= RELIEF_INTERVAL_SECONDS)
            ]
            for hook in due:
                hook.last_run = now

        for hook in due:
            before = self._monitor.sample(force=True)
            try:
                hook.action()
            except Exception:
                _log.exception("Release hook %s failed", hook.name)
                continue
            self._emit("RELEASE", hook.name, f"level {level.value}", before, duration_ms=None)

    # --- gates ---------------------------------------------------------------

    def headroom_for(self, extra_mb: int) -> tuple[bool, str]:
        """Would allocating `extra_mb` keep STC under the hard limit?

        The model layer asks before a load. This is STC's *own* ceiling; the
        machine's free memory is `ResourcePolicy`'s question, and both have to
        say yes.
        """
        snapshot = self._monitor.sample(force=True)
        if not snapshot.valid:
            return True, ""
        projected = snapshot.process_ram_mb + max(0, extra_mb)
        if projected >= self._config.process_hard_limit_mb:
            return False, (
                f"Titan Controls is already using {snapshot.process_ram_mb:.0f} MB and "
                f"this needs about {extra_mb} MB more, which is over its "
                f"{self._config.process_hard_limit_mb} MB ceiling."
            )
        return True, ""

    # --- diagnostics ---------------------------------------------------------

    def status(self) -> dict[str, Any]:
        snapshot = self._monitor.sample()
        return {
            **snapshot.to_dict(),
            "level": self._level.value,
            "mode": self._policy.mode.value,
            "activePage": self._active_page,
            "peakProcessRamMb": round(self._peak_process_mb, 1),
            "warningMb": self._config.process_warning_mb,
            "criticalMb": self._config.process_critical_mb,
            "hardLimitMb": self._config.process_hard_limit_mb,
            "jobs": self._jobs.status(),
            "releases": [hook.name for hook in self._releases],
        }

    def recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._log.recent(limit)

    # --- internals -----------------------------------------------------------

    def _take_before(self) -> ResourceSnapshot:
        with self._lock:
            pending = self._transition_before
        return pending or self._monitor.sample(force=True)

    def _emit(
        self,
        event: str,
        subject: str,
        reason: str,
        before: ResourceSnapshot,
        duration_ms: int,
    ) -> None:
        """Write a record once the "after" reading is meaningful."""
        started = time.monotonic()

        def finish() -> None:
            after = self._monitor.sample(force=True)
            self._remember_peak(after)
            self._log.record(
                event,
                page=subject if event.startswith("PAGE") else None,
                subject=None if event.startswith("PAGE") else subject,
                reason=reason,
                ramBeforeMb=round(before.process_ram_mb, 1),
                ramAfterMb=round(after.process_ram_mb, 1),
                processRamMb=round(after.process_ram_mb, 1),
                availableRamMb=after.available_ram_mb,
                durationMs=duration_ms,
                # How long after the event the "after" reading was taken.
                # Recorded rather than folded into the duration, so nobody
                # reads a 400 ms settle as a 400 ms unload.
                settleMs=int((time.monotonic() - started) * 1000),
                level=self._level.value,
            )

        self._defer(finish)

    def _remember_peak(self, snapshot: ResourceSnapshot) -> None:
        if snapshot.valid and snapshot.process_ram_mb > self._peak_process_mb:
            self._peak_process_mb = snapshot.process_ram_mb
