"""Task entity."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import Enum
from typing import Any

from stc.models.base import row_get


class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"
    CANCELLED = "cancelled"

    @property
    def label(self) -> str:
        return {
            TaskStatus.TODO: "To Do",
            TaskStatus.IN_PROGRESS: "In Progress",
            TaskStatus.BLOCKED: "Blocked",
            TaskStatus.DONE: "Done",
            TaskStatus.CANCELLED: "Cancelled",
        }[self]

    @property
    def is_closed(self) -> bool:
        return self in (TaskStatus.DONE, TaskStatus.CANCELLED)


class TaskPriority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"

    @property
    def label(self) -> str:
        return self.value.capitalize()

    @property
    def rank(self) -> int:
        """Sort weight — higher is more urgent."""
        return {
            TaskPriority.LOW: 0,
            TaskPriority.NORMAL: 1,
            TaskPriority.HIGH: 2,
            TaskPriority.URGENT: 3,
        }[self]


@dataclass(slots=True)
class Task:
    id: int | None = None
    project_id: int | None = None
    title: str = ""
    notes: str = ""
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.NORMAL
    due_on: str | None = None
    due_time: str | None = None
    completed_at: str | None = None
    sort_order: int = 0
    created_at: str = ""
    updated_at: str = ""

    # Joined for display only; never persisted on this table.
    project_name: str = ""

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Task:
        return cls(
            id=row["id"],
            project_id=row["project_id"],
            title=row["title"],
            notes=row["notes"],
            status=TaskStatus(row["status"]),
            priority=TaskPriority(row["priority"]),
            due_on=row["due_on"],
            due_time=row["due_time"],
            completed_at=row["completed_at"],
            sort_order=row["sort_order"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            project_name=row_get(row, "project_name", "") or "",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "projectId": self.project_id,
            "projectName": self.project_name,
            "title": self.title,
            "notes": self.notes,
            "status": self.status.value,
            "statusLabel": self.status.label,
            "priority": self.priority.value,
            "priorityLabel": self.priority.label,
            "dueOn": self.due_on,
            "dueTime": self.due_time,
            "completedAt": self.completed_at,
            "isDone": self.status is TaskStatus.DONE,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }
