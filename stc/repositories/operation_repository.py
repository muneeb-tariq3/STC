"""Operations log persistence."""

from __future__ import annotations

from typing import Any

from stc.models.operation import Operation, OperationStatus
from stc.repositories.base import BaseRepository, escape_like

_SELECT = """
SELECT o.*, p.name AS project_name
FROM operations o
LEFT JOIN projects p ON p.id = o.project_id
"""


class OperationRepository(BaseRepository):
    table = "operations"
    columns = (
        "project_id", "title", "category", "status", "amount_minor",
        "currency", "occurred_on", "notes", "created_at", "updated_at",
    )

    def create(self, values: dict[str, Any]) -> int:
        return self._insert(values)

    def update(self, operation_id: int, values: dict[str, Any]) -> None:
        self._update(operation_id, values)

    def get(self, operation_id: int) -> Operation | None:
        row = self._fetch_one(f"{_SELECT} WHERE o.id = ?", (operation_id,))
        return Operation.from_row(row) if row else None

    def list(
        self,
        *,
        status: OperationStatus | None = None,
        category: str | None = None,
        project_id: int | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[Operation]:
        clauses: list[str] = []
        params: list[Any] = []

        if status is not None:
            clauses.append("o.status = ?")
            params.append(status.value)
        if category:
            clauses.append("o.category = ? COLLATE NOCASE")
            params.append(category)
        if project_id is not None:
            clauses.append("o.project_id = ?")
            params.append(project_id)
        if since:
            clauses.append("o.occurred_on >= ?")
            params.append(since)
        if until:
            clauses.append("o.occurred_on <= ?")
            params.append(until)

        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        params.extend([limit, offset])
        sql = f"{_SELECT}{where} ORDER BY o.occurred_on DESC, o.id DESC LIMIT ? OFFSET ?"
        return [Operation.from_row(row) for row in self._fetch_all(sql, params)]

    def search(self, fragment: str, limit: int = 20) -> list[Operation]:
        pattern = f"%{escape_like(fragment)}%"
        rows = self._fetch_all(
            f"{_SELECT} WHERE o.title LIKE ? ESCAPE '\\' OR o.category LIKE ? ESCAPE '\\' "
            "ORDER BY o.occurred_on DESC LIMIT ?",
            (pattern, pattern, limit),
        )
        return [Operation.from_row(row) for row in rows]

    def categories(self) -> list[str]:
        """Distinct categories in use — offered as suggestions in the form."""
        rows = self._fetch_all(
            "SELECT DISTINCT category FROM operations WHERE category != '' "
            "ORDER BY category COLLATE NOCASE"
        )
        return [row["category"] for row in rows]

    def totals(self, since: str | None = None) -> dict[str, Any]:
        """Inflow / outflow / net, in minor units.

        Summed in SQL over INTEGER columns, so the arithmetic is exact.
        Cancelled entries are excluded — they did not happen.
        """
        where = "WHERE status != 'cancelled'"
        params: list[Any] = []
        if since:
            where += " AND occurred_on >= ?"
            params.append(since)

        row = self._fetch_one(
            f"""
            SELECT
                COALESCE(SUM(CASE WHEN amount_minor > 0 THEN amount_minor END), 0) AS inflow,
                COALESCE(SUM(CASE WHEN amount_minor < 0 THEN amount_minor END), 0) AS outflow,
                COALESCE(SUM(amount_minor), 0) AS net,
                COUNT(*) AS entries
            FROM operations {where}
            """,
            params,
        )
        if row is None:
            return {"inflowMinor": 0, "outflowMinor": 0, "netMinor": 0, "entries": 0}
        return {
            "inflowMinor": int(row["inflow"]),
            "outflowMinor": int(row["outflow"]),
            "netMinor": int(row["net"]),
            "entries": int(row["entries"]),
        }

    def counts_by_status(self) -> dict[str, int]:
        rows = self._fetch_all(
            "SELECT status, COUNT(*) AS n FROM operations GROUP BY status"
        )
        return {row["status"]: int(row["n"]) for row in rows}
