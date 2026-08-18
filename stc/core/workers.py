"""Background execution.

The Qt event loop thread must never block. Anything that can take longer than a
frame — SLM inference, model loading, the Windows application scan, import and
export — runs here.

Two pools exist deliberately:

* ``io`` — short, frequent, mostly-waiting work. Several threads are fine.
* ``heavy`` — single worker. SLM inference and model loading are serialised so
  a low-end CPU is never asked to run two language-model passes at once —
  two concurrent loads is an out-of-memory kill on an 8 GB machine.

Results are delivered back to the UI thread by the bridge layer, which is the
only place allowed to touch QObject state.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, TypeVar

from stc.core.logging_setup import get_logger

_log = get_logger("core.workers")

T = TypeVar("T")


def default_io_workers() -> int:
    """How many IO threads this machine should have.

    Sized from **physical** cores, not logical ones. Four was a constant, and
    on the two-core baseline that is four threads contending for two cores
    with the UI thread and the inference worker — oversubscription that costs
    context switches and buys nothing, because this pool's work is short and
    mostly waiting.

    Bounds: never fewer than two (one long read must not block every other),
    never more than four (beyond that the queue is not the constraint, the
    database lock is).
    """
    try:
        import psutil

        cores = psutil.cpu_count(logical=False) or 0
    except Exception:  # pragma: no cover - psutil is a hard dependency in practice
        cores = 0
    if not cores:
        cores = os.cpu_count() or 2
    return max(2, min(4, cores))


class WorkerPool:
    """Owns the application's background threads."""

    def __init__(self, io_workers: int = 0) -> None:
        workers = io_workers or default_io_workers()
        self._io = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="stc-io")
        self._heavy = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stc-heavy")
        self._shutdown = threading.Event()
        _log.info("Worker pools started (io=%d, heavy=1)", workers)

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
