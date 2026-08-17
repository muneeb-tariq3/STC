"""Calendar and scheduling logic."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from stc.core.errors import NotFoundError, ValidationError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory
from stc.models.base import TIMESTAMP_FORMAT
from stc.models.event import CalendarEvent, EventKind
from stc.repositories.event_repository import EventRepository
from stc.services.activity_service import ActivityService
from stc.services.task_service import TaskService

_log = get_logger("services.schedule")

DEFAULT_BLOCK_MINUTES = 60


class ScheduleService:
    def __init__(
        self,
        repository: EventRepository,
        tasks: TaskService,
        events: EventBus,
        activity: ActivityService,
    ) -> None:
        self._repo = repository
        self._tasks = tasks
        self._events = events
        self._activity = activity

    # --- reads ---------------------------------------------------------------

    def get(self, event_id: int) -> CalendarEvent:
        event = self._repo.get(event_id)
        if event is None:
            raise NotFoundError("That calendar entry no longer exists.")
        return event

    def day(self, on: date) -> list[CalendarEvent]:
        return self._repo.in_range(f"{on.isoformat()} 00:00:00", f"{on.isoformat()} 23:59:59")

    def week(self, containing: date) -> list[CalendarEvent]:
        start = containing - timedelta(days=containing.weekday())
        end = start + timedelta(days=6)
        return self._repo.in_range(f"{start.isoformat()} 00:00:00", f"{end.isoformat()} 23:59:59")

    def month(self, year: int, month: int) -> list[CalendarEvent]:
        start = date(year, month, 1)
        end = date(year + (month == 12), (month % 12) + 1, 1) - timedelta(days=1)
        return self._repo.in_range(f"{start.isoformat()} 00:00:00", f"{end.isoformat()} 23:59:59")

    def upcoming(self, limit: int = 10) -> list[CalendarEvent]:
        return self._repo.upcoming(datetime.now().strftime(TIMESTAMP_FORMAT), limit=limit)

    # --- writes --------------------------------------------------------------

    def create_event(
        self,
        title: str,
        starts_at: str,
        *,
        ends_at: str | None = None,
        description: str = "",
        kind: EventKind = EventKind.EVENT,
        all_day: bool = False,
        task_id: int | None = None,
        project_id: int | None = None,
        reminder_at: str | None = None,
    ) -> CalendarEvent:
        clean = (title or "").strip()
        if not clean:
            raise ValidationError("A calendar entry needs a title.", field="title")
        self._validate_span(starts_at, ends_at)

        event_id = self._repo.create(
            {
                "task_id": task_id,
                "project_id": project_id,
                "title": clean,
                "description": description.strip(),
                "kind": kind.value,
                "starts_at": starts_at,
                "ends_at": ends_at,
                "all_day": int(all_day),
                "reminder_at": reminder_at,
            }
        )
        self._events.publish(
            Event.SCHEDULE_CHANGED, source="schedule_service", action="created", id=event_id
        )
        self._activity.record(
            ActivityCategory.SCHEDULE, "created", f"Scheduled “{clean}”",
            entity_type="event", entity_id=event_id,
        )
        return self.get(event_id)

    def schedule_task(
        self, task_id: int, on: str, at: str | None = None, duration_minutes: int | None = None
    ) -> CalendarEvent:
        """Reserve calendar time for an existing task.

        Also writes the task's own due date, so the task list and the calendar
        cannot disagree about when the work is meant to happen.
        """
        task = self._tasks.get(task_id)
        start_time = at or "09:00"
        starts_at = f"{on} {start_time}:00"

        minutes = duration_minutes or DEFAULT_BLOCK_MINUTES
        ends_at = (
            datetime.strptime(starts_at, TIMESTAMP_FORMAT) + timedelta(minutes=minutes)
        ).strftime(TIMESTAMP_FORMAT)

        event = self.create_event(
            task.title,
            starts_at,
            ends_at=ends_at,
            kind=EventKind.TASK_BLOCK,
            task_id=task_id,
            project_id=task.project_id,
        )
        self._tasks.update(task_id, {"due_on": on, "due_time": at} if at else {"due_on": on})
        return event

    def reschedule(
        self, event_id: int, starts_at: str, ends_at: str | None = None
    ) -> CalendarEvent:
        event = self.get(event_id)
        self._validate_span(starts_at, ends_at)
        self._repo.update(event_id, {"starts_at": starts_at, "ends_at": ends_at})

        self._events.publish(
            Event.SCHEDULE_CHANGED, source="schedule_service", action="moved", id=event_id
        )
        self._activity.record(
            ActivityCategory.SCHEDULE, "rescheduled", f"Moved “{event.title}”",
            entity_type="event", entity_id=event_id,
        )
        return self.get(event_id)

    def edit(self, event_id: int, changes: dict[str, Any]) -> CalendarEvent:
        """Change an entry's descriptive fields.

        Separate from :meth:`reschedule`, which owns the time slot and its
        validation. Splitting them keeps "rename this" from having to restate
        a start and end time it isn't changing.
        """
        event = self.get(event_id)
        payload: dict[str, Any] = {}

        if "title" in changes:
            title = str(changes["title"]).strip()
            if not title:
                raise ValidationError("A calendar entry needs a title.", field="title")
            payload["title"] = title
        if "description" in changes:
            payload["description"] = str(changes["description"]).strip()
        if "reminder_at" in changes:
            payload["reminder_at"] = changes["reminder_at"]
        if "all_day" in changes:
            payload["all_day"] = int(bool(changes["all_day"]))
        if "project_id" in changes:
            payload["project_id"] = changes["project_id"]

        if not payload:
            return event

        self._repo.update(event_id, payload)
        self._events.publish(
            Event.SCHEDULE_CHANGED, source="schedule_service", action="updated", id=event_id
        )
        self._activity.record(
            ActivityCategory.SCHEDULE, "updated", f"Updated “{event.title}”",
            entity_type="event", entity_id=event_id,
        )
        return self.get(event_id)

    def delete(self, event_id: int) -> None:
        event = self.get(event_id)
        self._repo.delete(event_id)
        self._events.publish(
            Event.SCHEDULE_CHANGED, source="schedule_service", action="deleted", id=event_id
        )
        self._activity.record(
            ActivityCategory.SCHEDULE, "deleted", f"Removed “{event.title}”",
            entity_type="event", entity_id=event_id,
        )

    def due_reminders(self, lead_minutes: int = 0) -> list[CalendarEvent]:
        """Entries whose reminder time has arrived."""
        horizon = (datetime.now() + timedelta(minutes=lead_minutes)).strftime(TIMESTAMP_FORMAT)
        return self._repo.due_reminders(horizon)

    def mark_reminder_sent(self, event_id: int) -> None:
        """Consume a reminder that has been announced.

        Clearing `reminder_at` is what stops the next housekeeping tick
        re-announcing the same entry: a reminder is a one-shot, and the query
        that finds it has no other notion of "already delivered". The entry
        itself is untouched, and this deliberately records no activity — the
        user did not do anything.
        """
        self._repo.update(event_id, {"reminder_at": None})
        self._events.publish(
            Event.SCHEDULE_CHANGED, source="schedule_service", action="reminded", id=event_id
        )

    # --- helpers -------------------------------------------------------------

    @staticmethod
    def _validate_span(starts_at: str, ends_at: str | None) -> None:
        try:
            start = datetime.strptime(starts_at, TIMESTAMP_FORMAT)
        except ValueError as exc:
            raise ValidationError("That start time isn't valid.", field="starts_at") from exc
        if ends_at is None:
            return
        try:
            end = datetime.strptime(ends_at, TIMESTAMP_FORMAT)
        except ValueError as exc:
            raise ValidationError("That end time isn't valid.", field="ends_at") from exc
        if end < start:
            raise ValidationError("An entry can't end before it starts.", field="ends_at")


def summary_for(events: list[CalendarEvent]) -> dict[str, Any]:
    """Lightweight aggregate used by the dashboard."""
    return {
        "count": len(events),
        "next": events[0].to_dict() if events else None,
    }
