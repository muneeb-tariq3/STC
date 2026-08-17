"""Resource entity — a named, user-registered target STC is allowed to open.

The resources table is a *safety boundary*, not merely a convenience. Voice and
model-derived commands may only open targets that resolve to a registered
resource or to an entry in the scanned Windows application index; they can
never open an arbitrary path supplied by the model.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import Enum
from typing import Any

from stc.models.base import as_bool, row_get


class ResourceKind(str, Enum):
    FILE = "file"
    FOLDER = "folder"
    URL = "url"
    APPLICATION = "application"
    NOTE_LINK = "note_link"


@dataclass(slots=True)
class Resource:
    id: int | None = None
    project_id: int | None = None
    name: str = ""
    kind: ResourceKind = ResourceKind.FILE
    target: str = ""
    description: str = ""
    pinned: bool = False
    last_used_at: str | None = None
    use_count: int = 0
    created_at: str = ""
    updated_at: str = ""

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Resource:
        return cls(
            id=row["id"],
            project_id=row["project_id"],
            name=row["name"],
            kind=ResourceKind(row["kind"]),
            target=row["target"],
            description=row["description"],
            pinned=as_bool(row["pinned"]),
            last_used_at=row_get(row, "last_used_at"),
            use_count=row["use_count"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "projectId": self.project_id,
            "name": self.name,
            "kind": self.kind.value,
            "target": self.target,
            "description": self.description,
            "pinned": self.pinned,
            "lastUsedAt": self.last_used_at,
            "useCount": self.use_count,
        }
