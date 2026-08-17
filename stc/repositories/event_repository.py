"""Calendar / schedule persistence."""

from __future__ import annotations

from typing import Any

from stc.models.event import CalendarEvent
from stc.repositories.base import BaseRepository


class EventRepository(BaseRepository):
    table = "events"
    columns = (
        "task_id", "project_id", "title", "description", "kind",
        "starts_at", "ends_at", "all_day", "recurrence", "reminder_at",
        "created_at", "updated_at",
    )

    def create(self, values: dict[str, Any]) -> int:
        return self._insert(values)

    def update(self, event_id: int, values: dict[str, Any]) -> None:
        self._update(event_id, values)

    def get(self, event_id: int) -> CalendarEvent | None:
        row = self._fetch_one("SELECT * FROM events WHERE id = ?", (event_id,))
        return CalendarEvent.from_row(row) if row else None

    def in_range(self, start: str, end: str) -> list[CalendarEvent]:
        """Events overlapping ``[start, end]``.

        An event with no end time is treated as a point in time, which is why
        the second branch tests ``starts_at`` alone.
        """
        rows = self._fetch_all(
            """
            SELECT * FROM events
            WHERE (ends_at IS NOT NULL AND starts_at <= ? AND ends_at >= ?)
               OR (ends_at IS NULL AND starts_at BETWEEN ? AND ?)
            ORDER BY starts_at
            """,
            (end, start, start, end),
        )
        return [CalendarEvent.from_row(row) for row in rows]

    def for_task(self, task_id: int) -> list[CalendarEvent]:
        rows = self._fetch_all(
            "SELECT * FROM events WHERE task_id = ? ORDER BY starts_at", (task_id,)
        )
        return [CalendarEvent.from_row(row) for row in rows]

    def upcoming(self, from_stamp: str, limit: int = 10) -> list[CalendarEvent]:
        rows = self._fetch_all(
            "SELECT * FROM events WHERE starts_at >= ? ORDER BY starts_at LIMIT ?",
            (from_stamp, limit),
        )
        return [CalendarEvent.from_row(row) for row in rows]

    def due_reminders(self, up_to: str) -> list[CalendarEvent]:
        rows = self._fetch_all(
            "SELECT * FROM events WHERE reminder_at IS NOT NULL AND reminder_at <= ? "
            "ORDER BY reminder_at",
            (up_to,),
        )
        return [CalendarEvent.from_row(row) for row in rows]
