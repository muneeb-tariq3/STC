"""Activity log entity — append-only record of what STC did."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ActivityCategory(str, Enum):
    TASK = "task"
    PROJECT = "project"
    SCHEDULE = "schedule"
    NOTE = "note"
    RESOURCE = "resource"
    SYSTEM = "system"
    COMMAND = "command"
    VOICE = "voice"


@dataclass(slots=True)
class ActivityEntry:
    id: int | None = None
    occurred_at: str = ""
    category: ActivityCategory = ActivityCategory.SYSTEM
    action: str = ""
    summary: str = ""
    entity_type: str = ""
    entity_id: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> ActivityEntry:
        try:
            metadata = json.loads(row["metadata"] or "{}")
        except json.JSONDecodeError:
            metadata = {}
        return cls(
            id=row["id"],
            occurred_at=row["occurred_at"],
            category=ActivityCategory(row["category"]),
            action=row["action"],
            summary=row["summary"],
            entity_type=row["entity_type"],
            entity_id=row["entity_id"],
            metadata=metadata,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "occurredAt": self.occurred_at,
            "category": self.category.value,
            "action": self.action,
            "summary": self.summary,
            "entityType": self.entity_type,
            "entityId": self.entity_id,
            "metadata": self.metadata,
        }
