"""Task persistence."""

from __future__ import annotations

from typing import Any

from stc.models.task import Task, TaskStatus
from stc.repositories.base import BaseRepository, escape_like

_SELECT = """
SELECT t.*, p.name AS project_name
FROM tasks t
LEFT JOIN projects p ON p.id = t.project_id
"""


class TaskRepository(BaseRepository):
    table = "tasks"
    columns = (
        "project_id", "title", "notes", "status", "priority",
        "due_on", "due_time", "completed_at", "sort_order",
        "created_at", "updated_at",
    )

    def create(self, values: dict[str, Any]) -> int:
        return self._insert(values)

    def update(self, task_id: int, values: dict[str, Any]) -> None:
        self._update(task_id, values)

    def get(self, task_id: int) -> Task | None:
        row = self._fetch_one(f"{_SELECT} WHERE t.id = ?", (task_id,))
        return Task.from_row(row) if row else None

    def list(
        self,
        *,
        project_id: int | None = None,
        status: TaskStatus | None = None,
        due_before: str | None = None,
        include_closed: bool = False,
        limit: int = 200,
        offset: int = 0,
    ) -> list[Task]:
        """Filtered task listing.

        Clauses are assembled from fixed fragments with bound parameters — no
        caller-supplied text ever reaches the SQL string itself.
        """
        clauses: list[str] = []
        params: list[Any] = []

        if project_id is not None:
            clauses.append("t.project_id = ?")
            params.append(project_id)
        if status is not None:
            clauses.append("t.status = ?")
            params.append(status.value)
        elif not include_closed:
            clauses.append("t.status NOT IN ('done', 'cancelled')")
        if due_before is not None:
            clauses.append("t.due_on IS NOT NULL AND t.due_on <= ?")
            params.append(due_before)

        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            f"{_SELECT}{where} "
            "ORDER BY t.due_on IS NULL, t.due_on, "
            "CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 "
            "WHEN 'normal' THEN 2 ELSE 3 END, t.sort_order, t.id DESC "
            "LIMIT ? OFFSET ?"
        )
        params.extend([limit, offset])
        return [Task.from_row(row) for row in self._fetch_all(sql, params)]

    def search(self, fragment: str, limit: int = 20) -> list[Task]:
        rows = self._fetch_all(
            f"{_SELECT} WHERE t.title LIKE ? ESCAPE '\\' OR t.notes LIKE ? ESCAPE '\\' "
            "ORDER BY t.updated_at DESC LIMIT ?",
            (f"%{escape_like(fragment)}%", f"%{escape_like(fragment)}%", limit),
        )
        return [Task.from_row(row) for row in rows]

    def due_between(self, start: str, end: str) -> list[Task]:
        rows = self._fetch_all(
            f"{_SELECT} WHERE t.due_on BETWEEN ? AND ? ORDER BY t.due_on, t.due_time",
            (start, end),
        )
        return [Task.from_row(row) for row in rows]

    def counts_by_status(self) -> dict[str, int]:
        rows = self._fetch_all("SELECT status, COUNT(*) AS n FROM tasks GROUP BY status")
        return {row["status"]: int(row["n"]) for row in rows}

    def next_sort_order(self, project_id: int | None) -> int:
        row = self._fetch_one(
            "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next FROM tasks "
            "WHERE project_id IS ?",
            (project_id,),
        )
        return int(row["next"]) if row else 0
