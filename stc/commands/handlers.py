"""Action handlers.

One function per action in the vocabulary. Each translates validated entities
into a service call and the service's return into a :class:`CommandResult`.

Handlers hold no business rules: if a handler is making a decision, that
decision belongs in a service where the UI can reach it too.

`build_handlers` is the single wiring point, and `verify_coverage` on the
dispatcher checks it against the vocabulary at startup — so a new action
without a handler stops the application immediately rather than surfacing as a
confusing runtime message.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from stc.commands.dispatcher import Handler
from stc.commands.intent import ValidatedIntent
from stc.commands.resolver import NAVIGATION_TARGETS
from stc.commands.vocabulary import Action
from stc.core.errors import ValidationError
from stc.core.result import CommandResult, ResultStatus
from stc.models.base import TIMESTAMP_FORMAT
from stc.models.event import EventKind
from stc.models.operation import OperationStatus
from stc.models.project import ProjectStatus
from stc.models.resource import ResourceKind
from stc.models.task import TaskPriority, TaskStatus
from stc.services.note_service import NoteService
from stc.services.operation_service import OperationService
from stc.services.project_service import ProjectService
from stc.services.resource_service import ResourceService
from stc.services.schedule_service import ScheduleService
from stc.services.search_service import SearchService
from stc.services.settings_service import SettingsService
from stc.services.system_service import SystemService
from stc.services.task_service import TaskService

DEFAULT_EVENT_MINUTES = 60
DEFAULT_EVENT_TIME = "09:00"

_TIME_ONLY = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def build_handlers(
    *,
    tasks: TaskService,
    projects: ProjectService,
    schedule: ScheduleService,
    notes: NoteService,
    resources: ResourceService,
    operations: OperationService,
    search: SearchService,
    settings: SettingsService,
    system: SystemService,
) -> dict[Action, Handler]:
    """Wire every action to its handler."""

    # --- tasks ---------------------------------------------------------------

    def create_task(intent: ValidatedIntent) -> CommandResult:
        priority = TaskPriority(intent.entity("priority", "normal"))
        task = tasks.create(
            intent.require("title"),
            project=intent.entity("project"),
            due_on=intent.entity("date"),
            due_time=intent.entity("time"),
            priority=priority,
            notes=intent.entity("notes", "") or "",
        )
        return CommandResult.success("", title=task.title, taskId=task.id, task=task.to_dict())

    def update_task(intent: ValidatedIntent) -> CommandResult:
        task = tasks.resolve(intent.require("task"))
        changes = {
            key: intent.entity(key)
            for key in ("title", "priority", "status", "notes", "project")
            if intent.entity(key) is not None
        }
        if intent.entity("date"):
            changes["due_on"] = intent.entity("date")
        if intent.entity("time"):
            changes["due_time"] = intent.entity("time")
        if not changes:
            return CommandResult.needs_input(
                "What should I change about it?", ["title"], intent=intent.action.value
            )
        updated = tasks.update(task.id, changes)
        return CommandResult.success("", title=updated.title, taskId=updated.id)

    def complete_task(intent: ValidatedIntent) -> CommandResult:
        task = tasks.complete(tasks.resolve(intent.require("task")).id)
        return CommandResult.success("", title=task.title, taskId=task.id)

    def delete_task(intent: ValidatedIntent) -> CommandResult:
        task = tasks.resolve(intent.require("task"))
        title = task.title
        tasks.delete(task.id)
        return CommandResult.success("", title=title)

    def list_tasks(intent: ValidatedIntent) -> CommandResult:
        project_id = None
        if intent.entity("project"):
            project_id = projects.resolve(intent.entity("project")).id

        status = TaskStatus(intent.entity("status")) if intent.entity("status") else None
        found = tasks.list(
            project_id=project_id,
            status=status,
            due_before=intent.entity("date"),
            include_closed=status is not None,
        )
        return CommandResult(
            status=ResultStatus.OK,
            message=_describe_task_list(found, intent),
            intent=intent.action.value,
            data={"tasks": [t.to_dict() for t in found], "count": len(found),
                  "navigate": "tasks"},
        )

    def schedule_task(intent: ValidatedIntent) -> CommandResult:
        task = tasks.resolve(intent.require("task"))
        event = schedule.schedule_task(
            task.id,
            intent.require("date"),
            at=intent.entity("time"),
            duration_minutes=intent.entity("duration"),
        )
        return CommandResult.success(
            "", title=task.title, eventId=event.id, startsAt=event.starts_at
        )

    # --- projects ------------------------------------------------------------

    def create_project(intent: ValidatedIntent) -> CommandResult:
        project = projects.create(
            intent.require("name"),
            description=intent.entity("description", "") or "",
            due_on=intent.entity("date"),
        )
        return CommandResult.success("", title=project.name, projectId=project.id)

    def update_project(intent: ValidatedIntent) -> CommandResult:
        project = projects.resolve(intent.require("project"))
        changes = {
            key: intent.entity(key)
            for key in ("name", "description", "status")
            if intent.entity(key) is not None
        }
        if intent.entity("date"):
            changes["due_on"] = intent.entity("date")
        if not changes:
            return CommandResult.needs_input(
                "What should I change about it?", ["name"], intent=intent.action.value
            )
        updated = projects.update(project.id, changes)
        return CommandResult.success("", title=updated.name, projectId=updated.id)

    def delete_project(intent: ValidatedIntent) -> CommandResult:
        project = projects.resolve(intent.require("project"))
        name = project.name
        projects.delete(project.id)
        return CommandResult.success("", title=name)

    def list_projects(intent: ValidatedIntent) -> CommandResult:
        status = ProjectStatus(intent.entity("status")) if intent.entity("status") else None
        found = projects.list(status=status)
        message = (
            "You have no projects yet." if not found
            else f"{len(found)} project{'s' if len(found) != 1 else ''}."
        )
        return CommandResult(
            status=ResultStatus.OK,
            message=message,
            intent=intent.action.value,
            data={"projects": [p.to_dict() for p in found], "count": len(found),
                  "navigate": "projects"},
        )

    # --- notes ---------------------------------------------------------------

    def create_note(intent: ValidatedIntent) -> CommandResult:
        project_id = (
            projects.resolve(intent.entity("project")).id if intent.entity("project") else None
        )
        note = notes.create(
            intent.require("body"),
            title=intent.entity("title", "") or "",
            project_id=project_id,
        )
        return CommandResult.success("", title=note.title, noteId=note.id)

    def update_note(intent: ValidatedIntent) -> CommandResult:
        note = notes.get(int(intent.require("note")))
        updated = notes.update(
            note.id,
            title=intent.entity("title"),
            body=intent.entity("body"),
            pinned=intent.entity("pinned"),
        )
        return CommandResult.success("", title=updated.title, noteId=updated.id)

    def delete_note(intent: ValidatedIntent) -> CommandResult:
        note = notes.get(int(intent.require("note")))
        title = note.title
        notes.delete(note.id)
        return CommandResult.success("", title=title)

    # --- calendar ------------------------------------------------------------

    def create_event(intent: ValidatedIntent) -> CommandResult:
        starts = f"{intent.require('date')} {intent.entity('time') or DEFAULT_EVENT_TIME}:00"
        minutes = int(intent.entity("duration") or DEFAULT_EVENT_MINUTES)
        project_id = (
            projects.resolve(intent.entity("project")).id if intent.entity("project") else None
        )
        event = schedule.create_event(
            intent.require("title"),
            starts,
            ends_at=_add_minutes(starts, minutes),
            description=intent.entity("description", "") or "",
            kind=EventKind.EVENT,
            project_id=project_id,
            reminder_at=_reminder_stamp(starts, intent.entity("reminder")),
        )
        return CommandResult.success("", title=event.title, eventId=event.id)

    def update_event(intent: ValidatedIntent) -> CommandResult:
        event = schedule.get(int(intent.require("event")))

        # A date or a time given alone keeps the other half of the existing
        # slot, so "move it to Friday" doesn't also reset the hour.
        current_date, _, current_clock = event.starts_at.partition(" ")
        starts = (
            f"{intent.entity('date') or current_date} "
            f"{intent.entity('time') or current_clock[:5]}:00"
        )
        # Moving an entry moves both ends of it. Keeping the stored `ends_at`
        # while the start moves to another day produces an entry that ends
        # before it begins, which the service rightly refuses — so the entry's
        # *duration* is what survives a move, not its old end timestamp.
        minutes = intent.entity("duration") or _duration_minutes(event)
        ends = _add_minutes(starts, int(minutes)) if minutes else None

        if intent.entity("date") or intent.entity("time") or intent.entity("duration"):
            schedule.reschedule(event.id, starts, ends)

        fields = {
            key: intent.entity(key)
            for key in ("title", "description")
            if intent.entity(key) is not None
        }
        # A reminder is expressed against the *new* slot, so this reads `starts`
        # rather than the stored value — "move it to Friday and remind me at 8"
        # must not leave the reminder on Tuesday.
        if intent.entity("reminder"):
            fields["reminder_at"] = _reminder_stamp(starts, intent.entity("reminder"))
        if fields:
            schedule.edit(event.id, fields)

        return CommandResult.success(
            "", title=intent.entity("title") or event.title, eventId=event.id
        )

    def delete_event(intent: ValidatedIntent) -> CommandResult:
        event = schedule.get(int(intent.require("event")))
        title = event.title
        schedule.delete(event.id)
        return CommandResult.success("", title=title)

    # --- resources -----------------------------------------------------------

    def create_resource(intent: ValidatedIntent) -> CommandResult:
        project_id = (
            projects.resolve(intent.entity("project")).id if intent.entity("project") else None
        )
        resource = resources.create(
            intent.require("name"),
            ResourceKind(intent.require("kind")),
            intent.require("target"),
            description=intent.entity("description", "") or "",
            project_id=project_id,
        )
        return CommandResult.success("", title=resource.name, resourceId=resource.id)

    def update_resource(intent: ValidatedIntent) -> CommandResult:
        resource = resources.get(int(intent.require("resource")))
        changes = {
            key: intent.entity(key)
            for key in ("name", "target", "description")
            if intent.entity(key) is not None
        }
        if intent.entity("kind"):
            changes["kind"] = ResourceKind(intent.entity("kind")).value
        if intent.entity("pinned") is not None:
            changes["pinned"] = intent.entity("pinned")
        updated = resources.update(resource.id, changes)
        return CommandResult.success("", title=updated.name, resourceId=updated.id)

    def delete_resource(intent: ValidatedIntent) -> CommandResult:
        resource = resources.get(int(intent.require("resource")))
        name = resource.name
        resources.delete(resource.id)
        return CommandResult.success("", title=name)

    # --- operations log ------------------------------------------------------

    def create_operation(intent: ValidatedIntent) -> CommandResult:
        operation = operations.create(
            intent.require("title"),
            category=intent.entity("category", "") or "",
            status=OperationStatus(intent.entity("status", "pending")),
            amount=intent.entity("amount"),
            currency=intent.entity("currency", "") or "",
            occurred_on=intent.entity("date"),
            notes=intent.entity("notes", "") or "",
            project=intent.entity("project"),
        )
        return CommandResult.success("", title=operation.title, operationId=operation.id)

    def update_operation(intent: ValidatedIntent) -> CommandResult:
        operation = operations.resolve(intent.require("operation"))
        changes = {
            key: intent.entity(key)
            for key in ("title", "category", "status", "notes", "currency",
                        "amount", "project")
            if intent.entity(key) is not None
        }
        if intent.entity("date"):
            changes["occurred_on"] = intent.entity("date")
        if not changes:
            return CommandResult.needs_input(
                "What should I change about it?", ["title"], intent=intent.action.value
            )
        updated = operations.update(operation.id, changes)
        return CommandResult.success("", title=updated.title, operationId=updated.id)

    def delete_operation(intent: ValidatedIntent) -> CommandResult:
        operation = operations.resolve(intent.require("operation"))
        title = operation.title
        operations.delete(operation.id)
        return CommandResult.success("", title=title)

    def list_operations(intent: ValidatedIntent) -> CommandResult:
        status = OperationStatus(intent.entity("status")) if intent.entity("status") else None
        found = operations.list(status=status, category=intent.entity("category"))
        plural = "entry" if len(found) == 1 else "entries"
        return CommandResult(
            status=ResultStatus.OK,
            message="Nothing logged yet." if not found else f"{len(found)} {plural}.",
            intent=intent.action.value,
            data={"operations": [o.to_dict() for o in found], "count": len(found),
                  "navigate": "operations"},
        )

    # --- Windows -------------------------------------------------------------

    def open_application(intent: ValidatedIntent) -> CommandResult:
        name = system.open_application(intent.require("target"))
        return CommandResult.success("", title=name)

    def close_application(intent: ValidatedIntent) -> CommandResult:
        # `pid` is present only when the Applications page picked a specific
        # window; every other source resolves by name, as before.
        name = system.close_application(
            intent.require("target"), pid=intent.entity("pid")
        )
        return CommandResult.success("", title=name)

    def open_folder(intent: ValidatedIntent) -> CommandResult:
        name = system.open_folder(intent.require("target"))
        return CommandResult.success("", title=name)

    def open_file(intent: ValidatedIntent) -> CommandResult:
        name = system.open_file(intent.require("target"))
        return CommandResult.success("", title=name)

    def open_url(intent: ValidatedIntent) -> CommandResult:
        url = system.open_url(intent.require("target"))
        return CommandResult.success("", title=url)

    def web_search(intent: ValidatedIntent) -> CommandResult:
        query = intent.require("query")
        system.web_search(query, engine=intent.entity("engine"))
        return CommandResult.success("", title=query)

    # --- application ---------------------------------------------------------

    def navigate(intent: ValidatedIntent) -> CommandResult:
        target = str(intent.require("target")).lower()
        page = NAVIGATION_TARGETS.get(target, target)
        if page not in set(NAVIGATION_TARGETS.values()):
            raise ValidationError(f"There's no “{target}” page.")
        return CommandResult.success("", intent=intent.action.value, navigate=page)

    def run_search(intent: ValidatedIntent) -> CommandResult:
        query = intent.require("query")
        results = search.search(query)
        return CommandResult(
            status=ResultStatus.OK,
            message=(
                f"Nothing matched “{query}”." if not results
                else f"{len(results)} result{'s' if len(results) != 1 else ''} for “{query}”."
            ),
            intent=intent.action.value,
            data={"results": [r.to_dict() for r in results], "query": query},
        )

    def change_setting(intent: ValidatedIntent) -> CommandResult:
        key = intent.require("setting")
        value = settings.set(key, intent.require("value"))
        return CommandResult.success("Updated.", title=key, key=key, value=value)

    # --- conversational ------------------------------------------------------

    def activated(intent: ValidatedIntent) -> CommandResult:
        # The response composer supplies the greeting; the handler only
        # confirms that activation is a legitimate no-op.
        return CommandResult.success("", intent=intent.action.value, listening=True)

    def confirm(intent: ValidatedIntent) -> CommandResult:
        # The handler only *reports* an approval. Applying it is the caller's
        # job: the bridge re-runs the command it was holding, with `confirmed`
        # passed as an argument. Nothing here can approve anything by itself.
        return CommandResult.success("", intent=intent.action.value, confirm=True)

    def cancel(intent: ValidatedIntent) -> CommandResult:
        return CommandResult.success("", intent=intent.action.value, cancelled=True)

    return {
        Action.CREATE_TASK: create_task,
        Action.UPDATE_TASK: update_task,
        Action.COMPLETE_TASK: complete_task,
        Action.DELETE_TASK: delete_task,
        Action.LIST_TASKS: list_tasks,
        Action.SCHEDULE_TASK: schedule_task,

        Action.CREATE_PROJECT: create_project,
        Action.UPDATE_PROJECT: update_project,
        Action.DELETE_PROJECT: delete_project,
        Action.LIST_PROJECTS: list_projects,

        Action.CREATE_NOTE: create_note,
        Action.UPDATE_NOTE: update_note,
        Action.DELETE_NOTE: delete_note,

        Action.CREATE_EVENT: create_event,
        Action.UPDATE_EVENT: update_event,
        Action.DELETE_EVENT: delete_event,

        Action.CREATE_RESOURCE: create_resource,
        Action.UPDATE_RESOURCE: update_resource,
        Action.DELETE_RESOURCE: delete_resource,

        Action.CREATE_OPERATION: create_operation,
        Action.UPDATE_OPERATION: update_operation,
        Action.DELETE_OPERATION: delete_operation,
        Action.LIST_OPERATIONS: list_operations,

        Action.OPEN_APPLICATION: open_application,
        Action.CLOSE_APPLICATION: close_application,
        Action.OPEN_FOLDER: open_folder,
        Action.OPEN_FILE: open_file,
        Action.OPEN_URL: open_url,
        Action.WEB_SEARCH: web_search,

        Action.NAVIGATE: navigate,
        Action.SEARCH: run_search,
        Action.CHANGE_SETTING: change_setting,

        Action.ASSISTANT_ACTIVATED: activated,
        Action.CONFIRM: confirm,
        Action.CANCEL: cancel,
    }


def _add_minutes(stamp: str, minutes: int) -> str:
    """Shift a ``YYYY-MM-DD HH:MM:SS`` stamp forward."""
    return (
        datetime.strptime(stamp, TIMESTAMP_FORMAT) + timedelta(minutes=minutes)
    ).strftime(TIMESTAMP_FORMAT)


def _duration_minutes(event: Any) -> int | None:
    """How long an entry lasts, or ``None`` for a point in time."""
    if not event.ends_at:
        return None
    try:
        start = datetime.strptime(event.starts_at, TIMESTAMP_FORMAT)
        end = datetime.strptime(event.ends_at, TIMESTAMP_FORMAT)
    except ValueError:
        return None
    return max(0, int((end - start).total_seconds() // 60)) or None


def _reminder_stamp(starts_at: str, reminder: str | None) -> str | None:
    """Turn a `reminder` entity into a timestamp against the entry's own slot.

    The validator only lets a date (`YYYY-MM-DD`) or a clock time (`HH:MM`)
    through, which covers both natural phrasings: "remind me at 8" means eight
    on the day of the entry, and "remind me on Friday" means the morning of
    that day. Anything else was already dropped upstream.
    """
    if not reminder:
        return None
    if _TIME_ONLY.match(reminder):
        return f"{starts_at[:10]} {reminder}:00"
    if _DATE_ONLY.match(reminder):
        return f"{reminder} {DEFAULT_EVENT_TIME}:00"
    return None


def _describe_task_list(found: list, intent: ValidatedIntent) -> str:
    """Phrase a task-list result so a spoken answer is actually useful."""
    if not found:
        when = intent.entity("date")
        if when == date.today().isoformat():
            return "Nothing due today."
        return "No tasks match that."

    count = len(found)
    if count <= 3:
        titles = ", ".join(task.title for task in found)
        return f"{count} task{'s' if count != 1 else ''}: {titles}."
    return f"{count} tasks. The first is “{found[0].title}”."
