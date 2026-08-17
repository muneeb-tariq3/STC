"""Notifications and toasts for QML."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from stc.bridge.base import BridgeObject, guarded
from stc.core.events import Event, EventBus, EventMessage
from stc.services.notification_service import NotificationService


class NotificationBridge(BridgeObject):
    notificationsChanged = Signal()
    unreadCountChanged = Signal(int)
    toastRaised = Signal("QVariant")
    """A transient notification the shell should show and auto-dismiss."""

    def __init__(self, notifications: NotificationService, events: EventBus) -> None:
        super().__init__()
        self._service = notifications
        events.subscribe(Event.NOTIFICATION_RAISED, self._on_raised)

    @Property(int, notify=unreadCountChanged)
    def unreadCount(self) -> int:
        return self._service.unread_count()

    @Slot(result="QVariant")
    @Slot(bool, result="QVariant")
    @guarded(default=[])
    def list(self, unread_only: bool = False) -> list[dict[str, Any]]:
        return [item.to_dict() for item in self._service.list(unread_only)]

    @Slot(int)
    @guarded
    def markRead(self, notification_id: int) -> None:
        self._service.mark_read(notification_id)
        self._announce()

    @Slot()
    @guarded
    def markAllRead(self) -> None:
        self._service.mark_all_read()
        self._announce()

    @Slot(int)
    @guarded
    def dismiss(self, notification_id: int) -> None:
        self._service.dismiss(notification_id)
        self._announce()

    @Slot()
    @guarded
    def clear(self) -> None:
        self._service.clear()
        self._announce()

    def _on_raised(self, message: EventMessage) -> None:
        payload = message.payload.get("notification", {})

        def publish() -> None:
            self.notificationsChanged.emit()
            self.unreadCountChanged.emit(self._service.unread_count())
            if payload.get("transient"):
                self.toastRaised.emit(payload)

        self.post(publish)

    def _announce(self) -> None:
        self.notificationsChanged.emit()
        self.unreadCountChanged.emit(self._service.unread_count())
