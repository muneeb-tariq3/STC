"""Note entity."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from stc.models.base import as_bool


@dataclass(slots=True)
class Note:
    id: int | None = None
    project_id: int | None = None
    task_id: int | None = None
    title: str = ""
    body: str = ""
    pinned: bool = False
    created_at: str = ""
    updated_at: str = ""

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Note:
        return cls(
            id=row["id"],
            project_id=row["project_id"],
            task_id=row["task_id"],
            title=row["title"],
            body=row["body"],
            pinned=as_bool(row["pinned"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "projectId": self.project_id,
            "taskId": self.task_id,
            "title": self.title,
            "body": self.body,
            "pinned": self.pinned,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }
