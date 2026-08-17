"""Repository base class.

Provides the small set of primitives every repository needs so concrete
repositories stay declarative. Column names are never interpolated from caller
input — only from a repository's own `columns` allow-list — which is what keeps
the generic helpers injection-safe.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from typing import Any, ClassVar

from stc.core.errors import DatabaseError, NotFoundError
from stc.core.logging_setup import get_logger
from stc.db.connection import Database
from stc.models.base import now_stamp

_log = get_logger("repositories")


def escape_like(fragment: str) -> str:
    """Neutralise LIKE wildcards so a literal '%' searches for '%'.

    Always pair with ``ESCAPE '\\'`` in the SQL, otherwise a user typing '%'
    into search would match every row.
    """
    return fragment.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BaseRepository:
    """Shared query helpers bound to one table."""

    table: ClassVar[str] = ""
    columns: ClassVar[tuple[str, ...]] = ()
    """Writable columns, in the order they appear in the schema."""

    def __init__(self, database: Database) -> None:
        self._db = database

    # --- low-level -----------------------------------------------------------

    def _fetch_one(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Row | None:
        with self._db.read() as conn:
            return conn.execute(sql, params).fetchone()

    def _fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        with self._db.read() as conn:
            return conn.execute(sql, params).fetchall()

    def _execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Run a write and return ``lastrowid``."""
        try:
            with self._db.transaction() as conn:
                cursor = conn.execute(sql, params)
                return int(cursor.lastrowid or 0)
        except sqlite3.IntegrityError as exc:
            raise DatabaseError(
                "That change conflicts with something already saved.",
                detail=f"{self.table}: {exc}",
            ) from exc
        except sqlite3.Error as exc:
            raise DatabaseError(detail=f"{self.table}: {exc}") from exc

    def _execute_many(self, sql: str, rows: Iterable[Sequence[Any]]) -> None:
        try:
            with self._db.transaction() as conn:
                conn.executemany(sql, rows)
        except sqlite3.Error as exc:
            raise DatabaseError(detail=f"{self.table}: {exc}") from exc

    # --- generic CRUD --------------------------------------------------------

    def _insert(self, values: dict[str, Any]) -> int:
        """Insert a row built only from this repository's declared columns.

        Timestamps are stamped only for tables that declare them: append-only
        tables like `activity` and `command_history` record `occurred_at`
        instead and have no created/updated columns at all.
        """
        payload = self._filtered(values)
        for column in ("created_at", "updated_at"):
            if column in self.columns:
                payload.setdefault(column, now_stamp())
        names = list(payload)
        placeholders = ", ".join("?" for _ in names)
        sql = f"INSERT INTO {self.table} ({', '.join(names)}) VALUES ({placeholders})"
        return self._execute(sql, [payload[name] for name in names])

    def _update(self, row_id: int, values: dict[str, Any]) -> None:
        """Patch a row. Unknown keys are dropped rather than trusted."""
        payload = self._filtered(values)
        if not payload:
            return
        if "updated_at" in self.columns:
            payload["updated_at"] = now_stamp()
        assignments = ", ".join(f"{name} = ?" for name in payload)
        sql = f"UPDATE {self.table} SET {assignments} WHERE id = ?"
        params = [*payload.values(), row_id]

        with self._db.transaction() as conn:
            cursor = conn.execute(sql, params)
            if cursor.rowcount == 0:
                raise NotFoundError(detail=f"{self.table} id={row_id}")

    def _filtered(self, values: dict[str, Any]) -> dict[str, Any]:
        """Keep only declared columns — an allow-list, not a deny-list."""
        unknown = set(values) - set(self.columns)
        if unknown:
            _log.debug("%s: ignoring non-column keys %s", self.table, sorted(unknown))
        return {k: v for k, v in values.items() if k in self.columns}

    def delete(self, row_id: int) -> None:
        with self._db.transaction() as conn:
            cursor = conn.execute(f"DELETE FROM {self.table} WHERE id = ?", (row_id,))
            if cursor.rowcount == 0:
                raise NotFoundError(detail=f"{self.table} id={row_id}")

    def exists(self, row_id: int) -> bool:
        return self._fetch_one(f"SELECT 1 FROM {self.table} WHERE id = ?", (row_id,)) is not None

    def count(self) -> int:
        row = self._fetch_one(f"SELECT COUNT(*) AS n FROM {self.table}")
        return int(row["n"]) if row else 0
