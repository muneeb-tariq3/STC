"""SQLite connection management.

STC is a desktop application with one writer, so a single database file with
WAL journalling is the right shape — no pooling, no server.

Connections are **thread-local**. `sqlite3` connections cannot be shared across
threads safely, and STC deliberately runs work on background threads, so each
thread gets its own connection to the same file. WAL mode lets background
readers proceed while the UI thread writes.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from stc.core.config import DatabaseConfig
from stc.core.errors import DatabaseError
from stc.core.logging_setup import get_logger

_log = get_logger("db.connection")


class Database:
    """Owns the SQLite file and hands out per-thread connections."""

    def __init__(self, path: Path, config: DatabaseConfig) -> None:
        self._path = path
        self._config = config
        self._local = threading.local()
        # Connections are tracked with the thread that created them: sqlite3
        # forbids using (including closing) a connection from another thread.
        self._all: list[tuple[int, sqlite3.Connection]] = []
        self._all_lock = threading.Lock()
        self._write_lock = threading.RLock()

    @property
    def path(self) -> Path:
        return self._path

    # --- connections ---------------------------------------------------------

    def connection(self) -> sqlite3.Connection:
        """The calling thread's connection, opened on first use."""
        existing = getattr(self._local, "conn", None)
        if existing is not None:
            return existing

        self._path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(
                self._path,
                timeout=self._config.busy_timeout_ms / 1000,
                isolation_level=None,  # explicit transactions only
                check_same_thread=True,
            )
        except sqlite3.Error as exc:
            raise DatabaseError(
                "Your Titan Controls database could not be opened.",
                detail=f"{self._path}: {exc}",
            ) from exc

        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA journal_mode={self._config.journal_mode}")
        conn.execute(f"PRAGMA synchronous={self._config.synchronous}")
        conn.execute(f"PRAGMA busy_timeout={self._config.busy_timeout_ms}")
        conn.execute(f"PRAGMA foreign_keys={'ON' if self._config.foreign_keys else 'OFF'}")

        self._local.conn = conn
        with self._all_lock:
            self._all.append((threading.get_ident(), conn))
        _log.debug("Opened SQLite connection on thread %s", threading.current_thread().name)
        return conn

    # --- transactions --------------------------------------------------------

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run a unit of work atomically.

        Writes are serialised process-wide by `_write_lock`, so two background
        threads cannot collide on the single writer SQLite allows.
        """
        conn = self.connection()
        with self._write_lock:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except Exception:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Read-only access. No lock: WAL allows concurrent readers."""
        yield self.connection()

    # --- maintenance ---------------------------------------------------------

    def checkpoint(self) -> None:
        """Fold the WAL back into the main file (before backup or shutdown)."""
        try:
            self.connection().execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error as exc:
            _log.warning("WAL checkpoint failed: %s", exc)

    def integrity_check(self) -> bool:
        row = self.connection().execute("PRAGMA integrity_check").fetchone()
        return bool(row) and row[0] == "ok"

    def shutdown(self) -> None:
        """Close the connections this thread is allowed to close.

        A connection can only be closed from the thread that opened it. By the
        time shutdown runs the worker pool has already stopped, so those
        threads are gone and their connections cannot be closed from here —
        they are released when the process exits, which is imminent and safe
        because the WAL has already been checkpointed.
        """
        with self._all_lock:
            tracked, self._all = self._all, []

        current = threading.get_ident()
        closed = 0
        orphaned = 0
        for owner, conn in tracked:
            if owner != current:
                orphaned += 1
                continue
            try:
                conn.close()
                closed += 1
            except sqlite3.Error:
                _log.warning("Failed to close a SQLite connection", exc_info=True)

        self._local = threading.local()
        _log.info(
            "Database closed (%d connection(s) closed, %d left to process exit)",
            closed, orphaned,
        )
