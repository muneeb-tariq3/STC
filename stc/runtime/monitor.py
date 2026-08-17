"""Machine measurement.

Sampling is polled at a slow interval (10 s by default) rather than driven by a
tight timer, because a monitor that itself burns CPU on a low-end laptop defeats
its own purpose. Nothing here allocates per-sample.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from datetime import datetime

from stc.core.logging_setup import get_logger

_log = get_logger("runtime.monitor")

try:
    import psutil

    _HAS_PSUTIL = True
except ImportError:  # pragma: no cover - psutil is a hard dependency in practice
    _HAS_PSUTIL = False


@dataclass(frozen=True, slots=True)
class ResourceSnapshot:
    """One measurement of the machine and of STC's own footprint."""

    total_ram_mb: int
    available_ram_mb: int
    used_percent: float
    cpu_percent: float
    process_ram_mb: float
    physical_cores: int
    logical_cores: int
    taken_at: str

    @property
    def valid(self) -> bool:
        """False when psutil is missing and the numbers are placeholders."""
        return self.total_ram_mb > 0

    def to_dict(self) -> dict[str, object]:
        return {
            "totalRamMb": self.total_ram_mb,
            "availableRamMb": self.available_ram_mb,
            "usedPercent": round(self.used_percent, 1),
            "cpuPercent": round(self.cpu_percent, 1),
            "processRamMb": round(self.process_ram_mb, 1),
            "physicalCores": self.physical_cores,
            "logicalCores": self.logical_cores,
            "takenAt": self.taken_at,
        }


class ResourceMonitor:
    """Samples RAM and CPU on demand, with a short cache."""

    def __init__(self, min_interval_seconds: float = 2.0) -> None:
        self._min_interval = min_interval_seconds
        self._cached: ResourceSnapshot | None = None
        self._cached_at = 0.0
        self._lock = threading.Lock()
        self._process = psutil.Process(os.getpid()) if _HAS_PSUTIL else None

    def sample(self, force: bool = False) -> ResourceSnapshot:
        """Return a snapshot, reusing a recent one unless `force` is set."""
        import time

        with self._lock:
            now = time.monotonic()
            if not force and self._cached and (now - self._cached_at) < self._min_interval:
                return self._cached

            snapshot = self._measure()
            self._cached = snapshot
            self._cached_at = now
            return snapshot

    def _measure(self) -> ResourceSnapshot:
        stamp = datetime.now().isoformat(timespec="seconds")

        if not _HAS_PSUTIL or self._process is None:
            _log.debug("psutil unavailable; resource management is degraded")
            return ResourceSnapshot(0, 0, 0.0, 0.0, 0.0, 1, 1, stamp)

        memory = psutil.virtual_memory()
        try:
            process_mb = self._process.memory_info().rss / (1024 * 1024)
        except Exception:
            process_mb = 0.0

        return ResourceSnapshot(
            total_ram_mb=int(memory.total / (1024 * 1024)),
            available_ram_mb=int(memory.available / (1024 * 1024)),
            used_percent=float(memory.percent),
            # interval=None returns the value since the previous call, which is
            # what we want: a blocking sample would stall the caller.
            cpu_percent=float(psutil.cpu_percent(interval=None)),
            process_ram_mb=process_mb,
            physical_cores=psutil.cpu_count(logical=False) or 1,
            logical_cores=psutil.cpu_count(logical=True) or 1,
            taken_at=stamp,
        )

    def recommended_threads(self, reserve: int = 1) -> int:
        """Inference thread count.

        Physical cores, minus a reserve **only when there are cores to spare**.
        A quad-core keeps one for the UI and the rest of the system; a
        dual-core does not, because the reserve costs more than it buys there.

        Measured on the baseline 2-core i5-6300U, steady-state inference:

            1 thread  -> 16.0 s      2 threads -> 11.9 s

        Reserving a core on that machine was a 35% tax on every answer, and the
        UI thread it protects is idle waiting for exactly that answer. Under
        memory or CPU pressure `ResourcePolicy.recommended_threads` still
        overrides this down to 1.
        """
        snapshot = self.sample()
        cores = snapshot.physical_cores or 1
        if cores < 4:
            return max(1, cores)
        return max(1, cores - reserve)
