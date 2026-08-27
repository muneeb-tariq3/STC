"""Lifecycle and resource logging.

Page loads, model loads and background jobs are the three things whose cost is
invisible in the ordinary application log: each is a memory event, and each is
interesting only next to the numbers that surrounded it. They get their own
line format and their own file (`logs/lifecycle.log`) so a session's memory
history can be read end to end without the rest of the log in the way.

One record is one line of `key=value` pairs — greppable, and cheap enough that
recording is never a reason not to record:

    2026-08-19 11:04:02 | PAGE_LOAD      | page=tasks reason=navigation …

**No user content is ever written here.** A job carries a channel and a label
("assistant.ask"), never the sentence the user typed; a model record carries
token counts, never tokens. That is a hard rule, not a default: this file is
the one a user is most likely to send to someone else.
"""

from __future__ import annotations

import logging
import logging.handlers
import threading
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

_FORMAT = "%(asctime)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

RING_SIZE = 240
"""How many recent records are kept in memory for the diagnostics view. Small
and fixed: a lifecycle log that itself grows without bound would be a joke."""


def _format(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.1f}"
    if isinstance(value, bool):
        return "yes" if value else "no"
    text = str(value)
    return text.replace(" ", "_") if " " in text else text


class LifecycleLog:
    """Writes lifecycle records and keeps the most recent ones in memory."""

    def __init__(self, logs_dir: Path | None = None, max_bytes: int = 1_000_000) -> None:
        self._lock = threading.Lock()
        self._ring: deque[dict[str, Any]] = deque(maxlen=RING_SIZE)
        self._logger = logging.getLogger("stc.lifecycle")
        # Its own file, and deliberately not propagated: every one of these
        # records would otherwise appear twice, once here and once in stc.log.
        self._logger.propagate = False
        self._logger.setLevel(logging.INFO)

        if logs_dir is not None:
            # The logger is a process-wide singleton and this class is not, so
            # a new instance takes over the file rather than appending a second
            # handler to it. The application builds exactly one; tests build
            # several, and each must write where it was told to.
            for existing in list(self._logger.handlers):
                if getattr(existing, "_stc_lifecycle", False):
                    self._logger.removeHandler(existing)
                    existing.close()
            try:
                logs_dir.mkdir(parents=True, exist_ok=True)
                handler: logging.Handler = logging.handlers.RotatingFileHandler(
                    logs_dir / "lifecycle.log",
                    maxBytes=max_bytes,
                    backupCount=2,
                    encoding="utf-8",
                )
                handler.setFormatter(logging.Formatter(_FORMAT, datefmt=_DATE_FORMAT))
            except OSError:
                # A log that cannot be opened must not stop the application.
                handler = logging.NullHandler()
            handler._stc_lifecycle = True  # type: ignore[attr-defined]
            self._logger.addHandler(handler)

    def record(self, event: str, **fields: Any) -> dict[str, Any]:
        """Write one record. Fields whose value is None are dropped."""
        entry: dict[str, Any] = {
            "at": datetime.now().isoformat(timespec="seconds"),
            "event": event,
        }
        entry.update({key: value for key, value in fields.items() if value is not None})

        line = " ".join(
            f"{key}={_format(value)}"
            for key, value in entry.items()
            if key not in ("at", "event")
        )
        with self._lock:
            self._ring.append(entry)
        self._logger.info("%-14s | %s", event, line)
        return entry

    def recent(self, limit: int = 50, event_prefix: str = "") -> list[dict[str, Any]]:
        """The newest records first, optionally filtered by event prefix."""
        with self._lock:
            entries = list(self._ring)
        if event_prefix:
            entries = [e for e in entries if str(e["event"]).startswith(event_prefix)]
        return list(reversed(entries))[:limit]
