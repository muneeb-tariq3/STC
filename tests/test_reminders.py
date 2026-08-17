"""Reminders and notifications.

The reminder path is the only part of STC that speaks without being asked, so
the properties worth pinning down are all about restraint: it announces what
the user scheduled, it announces it once, and it says nothing at all when
notifications are switched off.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from stc.commands.intent import Intent
from stc.commands.vocabulary import Action
from stc.models.base import TIMESTAMP_FORMAT


def run(context, action: Action, *, confirmed: bool = False, **entities):
    return context.router.handle_intent(
        Intent.from_ui(action, **entities), confirmed=confirmed
    )


def _past_stamp(minutes: int = 5) -> str:
    return (datetime.now() - timedelta(minutes=minutes)).strftime(TIMESTAMP_FORMAT)


# --- calendar reminders ------------------------------------------------------

def test_a_due_reminder_is_announced_once(app_context):
    event = app_context.schedule.create_event(
        "Board call",
        (datetime.now() + timedelta(hours=1)).strftime(TIMESTAMP_FORMAT),
        reminder_at=_past_stamp(),
    )

    assert app_context.reminders.tick() == 1
    raised = app_context.notifications.list()
    assert [n.title for n in raised] == ["Board call"]

    # The second tick must stay silent: the reminder is spent, not merely
    # "recently seen".
    assert app_context.reminders.tick() == 0
    assert len(app_context.notifications.list()) == 1
    assert app_context.schedule.get(event.id).reminder_at is None


def test_a_future_reminder_stays_quiet(app_context):
    app_context.schedule.create_event(
        "Later",
        (datetime.now() + timedelta(days=2)).strftime(TIMESTAMP_FORMAT),
        reminder_at=(datetime.now() + timedelta(days=1)).strftime(TIMESTAMP_FORMAT),
    )
    assert app_context.reminders.tick() == 0
    assert app_context.notifications.list() == []


def test_lead_time_pulls_a_reminder_forward(app_context):
    """A 10-minute lead must catch a reminder set 5 minutes from now."""
    app_context.settings.set("notifications.reminder_lead_minutes", 10)
    app_context.schedule.create_event(
        "Standup",
        (datetime.now() + timedelta(minutes=30)).strftime(TIMESTAMP_FORMAT),
        reminder_at=(datetime.now() + timedelta(minutes=5)).strftime(TIMESTAMP_FORMAT),
    )
    assert app_context.reminders.tick() == 1


def test_nothing_is_announced_when_notifications_are_off(app_context):
    app_context.settings.set("notifications.enabled", False)
    app_context.schedule.create_event(
        "Silent", (datetime.now() + timedelta(hours=1)).strftime(TIMESTAMP_FORMAT),
        reminder_at=_past_stamp(),
    )

    assert app_context.reminders.tick() == 0
    assert app_context.notifications.list() == []
    # And the reminder is *not* consumed, so turning notifications back on
    # still delivers it rather than silently dropping it.
    app_context.settings.set("notifications.enabled", True)
    assert app_context.reminders.tick() == 1


# --- task due dates ----------------------------------------------------------

def test_a_task_due_today_is_announced_once(app_context):
    run(app_context, Action.CREATE_TASK, title="File the return",
        date=date.today().isoformat())

    assert app_context.reminders.tick() == 1
    assert app_context.notifications.list()[0].title == "File the return"

    # Repeated ticks through the day must not re-announce it.
    assert app_context.reminders.tick() == 0


def test_an_overdue_task_is_announced_as_a_warning(app_context):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    run(app_context, Action.CREATE_TASK, title="Late one", date=yesterday)

    app_context.reminders.tick()
    notification = app_context.notifications.list()[0]
    assert notification.severity.value == "warning"
    assert yesterday in notification.body


def test_completed_tasks_are_not_announced(app_context):
    created = run(app_context, Action.CREATE_TASK, title="Already done",
                  date=date.today().isoformat())
    run(app_context, Action.COMPLETE_TASK, task=created.data["taskId"])

    assert app_context.reminders.tick() == 0


# --- the reminder entity on the command pipeline -----------------------------

def test_creating_an_event_with_a_reminder_time(app_context):
    created = run(app_context, Action.CREATE_EVENT,
                  title="Review", date="2026-09-01", time="14:00", reminder="13:30")
    assert created.ok

    event = app_context.schedule.get(created.data["eventId"])
    assert event.reminder_at == "2026-09-01 13:30:00"


def test_moving_an_event_moves_its_reminder(app_context):
    created = run(app_context, Action.CREATE_EVENT,
                  title="Review", date="2026-09-01", time="14:00", reminder="13:30")
    event_id = created.data["eventId"]

    moved = run(app_context, Action.UPDATE_EVENT,
                event=event_id, date="2026-09-04", reminder="08:00")
    assert moved.ok
    assert app_context.schedule.get(event_id).reminder_at == "2026-09-04 08:00:00"


def test_moving_an_event_preserves_its_length(app_context):
    """A 60-minute entry moved to another day is still 60 minutes long."""
    created = run(app_context, Action.CREATE_EVENT,
                  title="Workshop", date="2026-09-01", time="09:00", duration=90)
    event_id = created.data["eventId"]

    run(app_context, Action.UPDATE_EVENT, event=event_id, date="2026-09-08")

    event = app_context.schedule.get(event_id)
    assert event.starts_at == "2026-09-08 09:00:00"
    assert event.ends_at == "2026-09-08 10:30:00"


# --- pinning through the pipeline --------------------------------------------

def test_notes_and_resources_can_be_pinned(app_context):
    note = run(app_context, Action.CREATE_NOTE, body="Keep this at the top")
    note_id = note.data["noteId"]

    assert run(app_context, Action.UPDATE_NOTE, note=note_id, pinned=True).ok
    assert app_context.notes.get(note_id).pinned is True
    assert run(app_context, Action.UPDATE_NOTE, note=note_id, pinned=False).ok
    assert app_context.notes.get(note_id).pinned is False

    resource = run(app_context, Action.CREATE_RESOURCE,
                   name="Specs", kind="folder", target="C:/specs")
    resource_id = resource.data["resourceId"]

    assert run(app_context, Action.UPDATE_RESOURCE, resource=resource_id, pinned=True).ok
    assert app_context.resources.get(resource_id).pinned is True


def test_an_unusable_pinned_value_changes_nothing(app_context):
    """A garbled value must not be read as "unpin"."""
    note = run(app_context, Action.CREATE_NOTE, body="Pinned note")
    note_id = note.data["noteId"]
    run(app_context, Action.UPDATE_NOTE, note=note_id, pinned=True)

    run(app_context, Action.UPDATE_NOTE, note=note_id, pinned="maybe")
    assert app_context.notes.get(note_id).pinned is True
