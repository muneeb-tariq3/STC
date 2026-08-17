"""Resource persistence."""

from __future__ import annotations

from typing import Any

from stc.models.base import now_stamp
from stc.models.resource import Resource, ResourceKind
from stc.repositories.base import BaseRepository, escape_like


class ResourceRepository(BaseRepository):
    table = "resources"
    columns = (
        "project_id", "name", "kind", "target", "description",
        "pinned", "last_used_at", "use_count", "created_at", "updated_at",
    )

    def create(self, values: dict[str, Any]) -> int:
        return self._insert(values)

    def update(self, resource_id: int, values: dict[str, Any]) -> None:
        self._update(resource_id, values)

    def get(self, resource_id: int) -> Resource | None:
        row = self._fetch_one("SELECT * FROM resources WHERE id = ?", (resource_id,))
        return Resource.from_row(row) if row else None

    def find_by_name(self, name: str, kind: ResourceKind | None = None) -> Resource | None:
        """Exact, case-insensitive name lookup.

        This is the safe path used by OPEN_* commands: the target comes from a
        row the user created, never from free text.
        """
        if kind is not None:
            row = self._fetch_one(
                "SELECT * FROM resources WHERE name = ? COLLATE NOCASE AND kind = ?",
                (name, kind.value),
            )
        else:
            row = self._fetch_one(
                "SELECT * FROM resources WHERE name = ? COLLATE NOCASE", (name,)
            )
        return Resource.from_row(row) if row else None

    def search(self, fragment: str, limit: int = 20) -> list[Resource]:
        rows = self._fetch_all(
            "SELECT * FROM resources WHERE name LIKE ? ESCAPE '\\' "
            "ORDER BY pinned DESC, use_count DESC, name LIMIT ?",
            (f"%{escape_like(fragment)}%", limit),
        )
        return [Resource.from_row(row) for row in rows]

    def list(
        self, kind: ResourceKind | None = None, project_id: int | None = None,
        limit: int = 200,
    ) -> list[Resource]:
        clauses: list[str] = []
        params: list[Any] = []
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind.value)
        if project_id is not None:
            clauses.append("project_id = ?")
            params.append(project_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        rows = self._fetch_all(
            f"SELECT * FROM resources{where} "
            "ORDER BY pinned DESC, use_count DESC, name LIMIT ?",
            params,
        )
        return [Resource.from_row(row) for row in rows]

    def record_use(self, resource_id: int) -> None:
        """Bump usage counters — feeds ranking in search and the palette."""
        self._execute(
            "UPDATE resources SET use_count = use_count + 1, last_used_at = ?, "
            "updated_at = ? WHERE id = ?",
            (now_stamp(), now_stamp(), resource_id),
        )
