"""In-application notifications.

Notifications live in memory, not in SQLite: they are transient UI state, and
their durable counterpart is already the activity log. Restarting STC should
not resurrect a week of stale toasts.

The service holds the model of record; the bridge mirrors it into QML.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.base import TIMESTAMP_FORMAT

_log = get_logger("services.notification")

MAX_RETAINED = 100


class Severity(str, Enum):
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"


@dataclass(slots=True)
class Notification:
    id: int
    title: str
    body: str = ""
    severity: Severity = Severity.INFO
    created_at: str = field(default_factory=lambda: datetime.now().strftime(TIMESTAMP_FORMAT))
    read: bool = False
    action: str = ""
    """Optional intent to run when the notification is clicked."""

    payload: dict[str, Any] = field(default_factory=dict)
    transient: bool = True
    """Transient notifications also surface as a toast; others only appear in
    the notifications panel."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "body": self.body,
            "severity": self.severity.value,
            "createdAt": self.created_at,
            "read": self.read,
            "action": self.action,
            "payload": self.payload,
            "transient": self.transient,
        }


class NotificationService:
    def __init__(self, events: EventBus) -> None:
        self._events = events
        self._items: list[Notification] = []
        self._ids = itertools.count(1)

    def notify(
        self,
        title: str,
        body: str = "",
        severity: Severity = Severity.INFO,
        *,
        action: str = "",
        payload: dict[str, Any] | None = None,
        transient: bool = True,
    ) -> Notification:
        notification = Notification(
            id=next(self._ids), title=title, body=body, severity=severity,
            action=action, payload=payload or {}, transient=transient,
        )
        self._items.insert(0, notification)
        del self._items[MAX_RETAINED:]

        self._events.publish(
            Event.NOTIFICATION_RAISED,
            source="notification_service",
            notification=notification.to_dict(),
        )
        return notification

    def list(self, unread_only: bool = False) -> list[Notification]:
        return [n for n in self._items if not unread_only or not n.read]

    def unread_count(self) -> int:
        return sum(1 for n in self._items if not n.read)

    def mark_read(self, notification_id: int) -> None:
        for item in self._items:
            if item.id == notification_id:
                item.read = True
                return

    def mark_all_read(self) -> None:
        for item in self._items:
            item.read = True

    def dismiss(self, notification_id: int) -> None:
        self._items = [n for n in self._items if n.id != notification_id]

    def clear(self) -> None:
        self._items.clear()
