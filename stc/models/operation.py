"""Operation entity — one dated operational record."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import Enum
from typing import Any

from stc.models.base import row_get


class OperationStatus(str, Enum):
    PLANNED = "planned"
    PENDING = "pending"
    COMPLETED = "completed"
    CANCELLED = "cancelled"

    @property
    def label(self) -> str:
        return self.value.capitalize()

    @property
    def tone(self) -> str:
        """Badge tone, matching the design's status chips."""
        return {
            OperationStatus.PLANNED: "info",
            OperationStatus.PENDING: "warning",
            OperationStatus.COMPLETED: "success",
            OperationStatus.CANCELLED: "neutral",
        }[self]


@dataclass(slots=True)
class Operation:
    id: int | None = None
    project_id: int | None = None
    title: str = ""
    category: str = ""
    status: OperationStatus = OperationStatus.PENDING
    amount_minor: int | None = None
    """Signed minor units. Positive is an inflow, negative an outflow,
    None means the entry carries no monetary value."""

    currency: str = ""
    occurred_on: str = ""
    notes: str = ""
    created_at: str = ""
    updated_at: str = ""

    project_name: str = ""

    @property
    def amount(self) -> float | None:
        """The amount in major units, for display only."""
        return None if self.amount_minor is None else self.amount_minor / 100

    @property
    def amount_display(self) -> str:
        """Formatted with an explicit sign, as the design's table shows."""
        if self.amount_minor is None:
            return ""
        value = abs(self.amount_minor) / 100
        sign = "-" if self.amount_minor < 0 else "+"
        prefix = f"{self.currency} " if self.currency else ""
        return f"{sign}{prefix}{value:,.2f}"

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Operation:
        return cls(
            id=row["id"],
            project_id=row["project_id"],
            title=row["title"],
            category=row["category"],
            status=OperationStatus(row["status"]),
            amount_minor=row["amount_minor"],
            currency=row["currency"],
            occurred_on=row["occurred_on"],
            notes=row["notes"],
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
            "category": self.category,
            "status": self.status.value,
            "statusLabel": self.status.label,
            "statusTone": self.status.tone,
            "amountMinor": self.amount_minor,
            "amount": self.amount,
            "amountDisplay": self.amount_display,
            "isInflow": self.amount_minor is not None and self.amount_minor > 0,
            "currency": self.currency,
            "occurredOn": self.occurred_on,
            "notes": self.notes,
        }
