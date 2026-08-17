"""Project persistence."""

from __future__ import annotations

from typing import Any

from stc.models.project import Project, ProjectStatus
from stc.repositories.base import BaseRepository, escape_like


class ProjectRepository(BaseRepository):
    table = "projects"
    columns = (
        "name", "description", "status", "color", "icon", "progress",
        "starts_on", "due_on", "created_at", "updated_at", "archived_at",
    )

    def create(self, values: dict[str, Any]) -> int:
        return self._insert(values)

    def update(self, project_id: int, values: dict[str, Any]) -> None:
        self._update(project_id, values)

    def get(self, project_id: int) -> Project | None:
        row = self._fetch_one("SELECT * FROM projects WHERE id = ?", (project_id,))
        return Project.from_row(row) if row else None

    def find_by_name(self, name: str) -> Project | None:
        """Exact, case-insensitive lookup — used to resolve spoken project names."""
        row = self._fetch_one(
            "SELECT * FROM projects WHERE name = ? COLLATE NOCASE", (name,)
        )
        return Project.from_row(row) if row else None

    def search_by_name(self, fragment: str, limit: int = 10) -> list[Project]:
        rows = self._fetch_all(
            "SELECT * FROM projects WHERE name LIKE ? ESCAPE '\\' "
            "ORDER BY status = 'active' DESC, name LIMIT ?",
            (f"%{escape_like(fragment)}%", limit),
        )
        return [Project.from_row(row) for row in rows]

    def list(
        self, status: ProjectStatus | None = None, limit: int = 200, offset: int = 0
    ) -> list[Project]:
        if status is not None:
            rows = self._fetch_all(
                "SELECT * FROM projects WHERE status = ? "
                "ORDER BY updated_at DESC LIMIT ? OFFSET ?",
                (status.value, limit, offset),
            )
        else:
            rows = self._fetch_all(
                "SELECT * FROM projects WHERE status != 'archived' "
                "ORDER BY updated_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            )
        return [Project.from_row(row) for row in rows]

    def counts_by_status(self) -> dict[str, int]:
        rows = self._fetch_all("SELECT status, COUNT(*) AS n FROM projects GROUP BY status")
        return {row["status"]: int(row["n"]) for row in rows}

    def recompute_progress(self, project_id: int) -> int:
        """Derive project progress from its tasks and store it.

        Progress is a cached aggregate, not an independently editable field, so
        it is recalculated here rather than trusted from the caller.
        """
        row = self._fetch_one(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) AS done
            FROM tasks
            WHERE project_id = ? AND status != 'cancelled'
            """,
            (project_id,),
        )
        total = int(row["total"]) if row else 0
        done = int(row["done"] or 0) if row else 0
        progress = round(done * 100 / total) if total else 0
        self._update(project_id, {"progress": progress})
        return progress


def _escape_like(fragment: str) -> str:
    """Neutralise LIKE wildcards so a literal '%' searches for '%'."""
    return fragment.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
