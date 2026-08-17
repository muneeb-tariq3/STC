"""Note persistence."""

from __future__ import annotations

from typing import Any

from stc.models.note import Note
from stc.repositories.base import BaseRepository, escape_like


class NoteRepository(BaseRepository):
    table = "notes"
    columns = (
        "project_id", "task_id", "title", "body", "pinned",
        "created_at", "updated_at",
    )

    def create(self, values: dict[str, Any]) -> int:
        return self._insert(values)

    def update(self, note_id: int, values: dict[str, Any]) -> None:
        self._update(note_id, values)

    def get(self, note_id: int) -> Note | None:
        row = self._fetch_one("SELECT * FROM notes WHERE id = ?", (note_id,))
        return Note.from_row(row) if row else None

    def list(
        self, project_id: int | None = None, task_id: int | None = None, limit: int = 200
    ) -> list[Note]:
        clauses: list[str] = []
        params: list[Any] = []
        if project_id is not None:
            clauses.append("project_id = ?")
            params.append(project_id)
        if task_id is not None:
            clauses.append("task_id = ?")
            params.append(task_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        rows = self._fetch_all(
            f"SELECT * FROM notes{where} ORDER BY pinned DESC, updated_at DESC LIMIT ?",
            params,
        )
        return [Note.from_row(row) for row in rows]

    def search(self, fragment: str, limit: int = 20) -> list[Note]:
        pattern = f"%{escape_like(fragment)}%"
        rows = self._fetch_all(
            "SELECT * FROM notes WHERE title LIKE ? ESCAPE '\\' OR body LIKE ? ESCAPE '\\' "
            "ORDER BY updated_at DESC LIMIT ?",
            (pattern, pattern, limit),
        )
        return [Note.from_row(row) for row in rows]
