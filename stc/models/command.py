"""Command history entity — one row per pipeline run."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class InputMode(str, Enum):
    TEXT = "text"
    VOICE = "voice"
    UI = "ui"
    """Issued by clicking something, not by typing or speaking."""


class CommandSource(str, Enum):
    DETERMINISTIC = "deterministic"
    """Resolved by pattern matching — the fast path, no model involved."""

    MODEL = "model"
    """Required the local SLM to interpret."""

    UI = "ui"
    """Constructed directly by a UI action; no interpretation needed."""


@dataclass(slots=True)
class CommandHistoryEntry:
    id: int | None = None
    occurred_at: str = ""
    raw_input: str = ""
    normalized: str = ""
    input_mode: InputMode = InputMode.TEXT
    intent: str = ""
    entities: dict[str, Any] = field(default_factory=dict)
    source: CommandSource = CommandSource.DETERMINISTIC
    status: str = "ok"
    error_code: str = ""
    duration_ms: int = 0

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> CommandHistoryEntry:
        try:
            entities = json.loads(row["entities"] or "{}")
        except json.JSONDecodeError:
            entities = {}
        return cls(
            id=row["id"],
            occurred_at=row["occurred_at"],
            raw_input=row["raw_input"],
            normalized=row["normalized"],
            input_mode=InputMode(row["input_mode"]),
            intent=row["intent"],
            entities=entities,
            source=CommandSource(row["source"]),
            status=row["status"],
            error_code=row["error_code"],
            duration_ms=row["duration_ms"],
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "occurredAt": self.occurred_at,
            "rawInput": self.raw_input,
            "intent": self.intent,
            "entities": self.entities,
            "source": self.source.value,
            "status": self.status,
            "durationMs": self.duration_ms,
        }
