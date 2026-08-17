"""Calendar event / schedule entity."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import Enum
from typing import Any

from stc.models.base import as_bool, row_get


class EventKind(str, Enum):
    EVENT = "event"
    """A standalone calendar entry."""

    TASK_BLOCK = "task_block"
    """Time reserved for a specific task; `task_id` is set."""

    REMINDER = "reminder"
    """A point-in-time nudge with no duration."""


@dataclass(slots=True)
class CalendarEvent:
    id: int | None = None
    task_id: int | None = None
    project_id: int | None = None
    title: str = ""
    description: str = ""
    kind: EventKind = EventKind.EVENT
    starts_at: str = ""
    ends_at: str | None = None
    all_day: bool = False
    recurrence: str = ""
    reminder_at: str | None = None
    created_at: str = ""
    updated_at: str = ""

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> CalendarEvent:
        return cls(
            id=row["id"],
            task_id=row["task_id"],
            project_id=row["project_id"],
            title=row["title"],
            description=row["description"],
            kind=EventKind(row["kind"]),
            starts_at=row["starts_at"],
            ends_at=row["ends_at"],
            all_day=as_bool(row["all_day"]),
            recurrence=row["recurrence"],
            reminder_at=row_get(row, "reminder_at"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "taskId": self.task_id,
            "projectId": self.project_id,
            "title": self.title,
            "description": self.description,
            "kind": self.kind.value,
            "startsAt": self.starts_at,
            "endsAt": self.ends_at,
            "allDay": self.all_day,
            "recurrence": self.recurrence,
            "reminderAt": self.reminder_at,
        }
