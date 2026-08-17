"""Project entity."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import Enum
from typing import Any

from stc.models.base import row_get


class ProjectStatus(str, Enum):
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    ARCHIVED = "archived"

    @property
    def label(self) -> str:
        return {
            ProjectStatus.ACTIVE: "On Track",
            ProjectStatus.ON_HOLD: "On Hold",
            ProjectStatus.COMPLETED: "Done",
            ProjectStatus.ARCHIVED: "Archived",
        }[self]


@dataclass(slots=True)
class Project:
    id: int | None = None
    name: str = ""
    description: str = ""
    status: ProjectStatus = ProjectStatus.ACTIVE
    color: str = ""
    icon: str = ""
    progress: int = 0
    starts_on: str | None = None
    due_on: str | None = None
    created_at: str = ""
    updated_at: str = ""
    archived_at: str | None = None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Project:
        return cls(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            status=ProjectStatus(row["status"]),
            color=row["color"],
            icon=row["icon"],
            progress=row["progress"],
            starts_on=row["starts_on"],
            due_on=row["due_on"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            archived_at=row_get(row, "archived_at"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "status": self.status.value,
            "statusLabel": self.status.label,
            "color": self.color,
            "icon": self.icon,
            "progress": self.progress,
            "startsOn": self.starts_on,
            "dueOn": self.due_on,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }
