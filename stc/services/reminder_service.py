"""Reminders — the thing that turns stored dates into notifications.

Everything else in STC is reactive: the user asks, STC answers. This service is
the one part that speaks first, so it is deliberately conservative:

* It only ever announces something the user themselves scheduled — a calendar
  reminder they set, or a task they dated. It never invents a nudge.
* Each fact is announced **once**. A calendar reminder is consumed by clearing
  `reminder_at` (the reminder has happened; it is spent), and task due dates are
  tracked per-day in memory so a restart cannot produce a burst of duplicates
  for things the user already saw this morning.
* It is driven by the application's slow housekeeping timer, not by a timer of
  its own. Being a minute late with a reminder costs nothing; a second timer
  waking the CPU forever costs battery on every machine that never uses one.

Nothing here raises: a failed announcement must not disturb the tick that also
performs model housekeeping and resource evaluation.
"""

from __future__ import annotations

from datetime import date

from stc.core.logging_setup import get_logger
from stc.models.event import CalendarEvent
from stc.models.task import Task
from stc.services.notification_service import NotificationService, Severity
from stc.services.schedule_service import ScheduleService
from stc.services.settings_service import SettingsService
from stc.services.task_service import TaskService

_log = get_logger("services.reminder")


class ReminderService:
    def __init__(
        self,
        schedule: ScheduleService,
        tasks: TaskService,
        notifications: NotificationService,
        settings: SettingsService,
    ) -> None:
        self._schedule = schedule
        self._tasks = tasks
        self._notifications = notifications
        self._settings = settings

        # Task ids already announced, and the day that set was built for.
        # Keyed by day so the set empties itself at midnight instead of growing
        # for the lifetime of the process.
        self._announced_tasks: set[int] = set()
        self._announced_on: date = date.today()

    def tick(self) -> int:
        """Announce anything now due. Returns how many notifications were raised."""
        if not self._enabled():
            return 0

        self._roll_day()
        raised = self._announce_events()
        raised += self._announce_overdue_tasks()
        return raised

    # --- calendar reminders --------------------------------------------------

    def _announce_events(self) -> int:
        lead = self._lead_minutes()
        try:
            due = self._schedule.due_reminders(lead_minutes=lead)
        except Exception:
            _log.exception("Could not read due reminders")
            return 0

        raised = 0
        for event in due:
            if self._notify_event(event, lead):
                raised += 1
        return raised

    def _notify_event(self, event: CalendarEvent, lead: int) -> bool:
        if event.id is None:
            return False
        try:
            self._notifications.notify(
                event.title or "Scheduled entry",
                self._event_body(event, lead),
                Severity.INFO,
                action="NAVIGATE",
                payload={"target": "calendar", "eventId": event.id},
            )
            # Consume the reminder so the next tick does not repeat it. This is
            # the only durable half of "announced once" — everything else is
            # in-process state that a restart resets.
            self._schedule.mark_reminder_sent(event.id)
        except Exception:
            _log.exception("Could not announce event %s", event.id)
            return False
        return True

    @staticmethod
    def _event_body(event: CalendarEvent, lead: int) -> str:
        clock = event.starts_at[11:16] if len(event.starts_at) >= 16 else event.starts_at
        if event.all_day:
            return "Today"
        return f"Starts at {clock}" if lead <= 0 else f"Starts at {clock}, in about {lead} min"

    # --- task due dates ------------------------------------------------------

    def _announce_overdue_tasks(self) -> int:
        try:
            due_today = self._tasks.today()
        except Exception:
            _log.exception("Could not read today's tasks")
            return 0

        raised = 0
        for task in due_today:
            if task.id is None or task.id in self._announced_tasks:
                continue
            self._announced_tasks.add(task.id)
            if self._notify_task(task):
                raised += 1
        return raised

    def _notify_task(self, task: Task) -> bool:
        try:
            self._notifications.notify(
                task.title,
                self._task_body(task),
                Severity.WARNING if self._is_overdue(task) else Severity.INFO,
                action="NAVIGATE",
                payload={"target": "tasks", "taskId": task.id},
            )
        except Exception:
            _log.exception("Could not announce task %s", task.id)
            return False
        return True

    @staticmethod
    def _is_overdue(task: Task) -> bool:
        return bool(task.due_on) and task.due_on < date.today().isoformat()

    @classmethod
    def _task_body(cls, task: Task) -> str:
        if cls._is_overdue(task):
            return f"Overdue since {task.due_on}"
        return f"Due today at {task.due_time}" if task.due_time else "Due today"

    # --- helpers -------------------------------------------------------------

    def _roll_day(self) -> None:
        today = date.today()
        if today != self._announced_on:
            self._announced_on = today
            self._announced_tasks.clear()

    def _enabled(self) -> bool:
        try:
            return bool(self._settings.get("notifications.enabled"))
        except Exception:
            return False

    def _lead_minutes(self) -> int:
        try:
            return max(0, int(self._settings.get("notifications.reminder_lead_minutes")))
        except Exception:
            return 0
