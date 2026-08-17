"""Background execution.

The Qt event loop thread must never block. Anything that can take longer than a
frame — SLM inference, model loading, the Windows application scan, import and
export — runs here.

Two pools exist deliberately:

* ``io`` — short, frequent, mostly-waiting work. Several threads are fine.
* ``heavy`` — single worker. SLM inference and model loading are serialised so
  a low-end CPU is never asked to run two 4B-parameter passes at once.

Results are delivered back to the UI thread by the bridge layer, which is the
only place allowed to touch QObject state.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, TypeVar

from stc.core.logging_setup import get_logger

_log = get_logger("core.workers")

T = TypeVar("T")


class WorkerPool:
    """Owns the application's background threads."""

    def __init__(self, io_workers: int = 4) -> None:
        self._io = ThreadPoolExecutor(max_workers=io_workers, thread_name_prefix="stc-io")
        self._heavy = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stc-heavy")
        self._shutdown = threading.Event()

    def submit_io(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> Future[T]:
        """Queue short background work (file, database, network-free I/O)."""
        return self._submit(self._io, fn, *args, **kwargs)

    def submit_heavy(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> Future[T]:
        """Queue CPU-bound work. Serialised: at most one runs at a time."""
        return self._submit(self._heavy, fn, *args, **kwargs)

    def _submit(
        self, pool: ThreadPoolExecutor, fn: Callable[..., T], *args: Any, **kwargs: Any
    ) -> Future[T]:
        if self._shutdown.is_set():
            future: Future[T] = Future()
            future.cancel()
            return future
        return pool.submit(self._guard, fn, *args, **kwargs)

    @staticmethod
    def _guard(fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        try:
            return fn(*args, **kwargs)
        except Exception:
            # Re-raised into the Future for the caller, but logged here so a
            # future nobody inspects still leaves a trace.
            _log.exception("Background task %s failed", getattr(fn, "__name__", fn))
            raise

    def shutdown(self, wait: bool = True) -> None:
        self._shutdown.set()
        self._io.shutdown(wait=wait, cancel_futures=True)
        self._heavy.shutdown(wait=wait, cancel_futures=True)
        _log.info("Worker pools stopped")
