"""Read access to application data for QML.

A deliberately simple shape: slots that return plain lists of dicts, which QML
repeaters and `ListView`s consume directly. That is adequate for the collection
sizes STC deals with (hundreds of rows, not hundreds of thousands) and it keeps
the boundary obvious.

When a list grows large enough that rebuilding it per change is visible, the
migration path is per-entity `QAbstractListModel` subclasses in this package —
the QML call sites stay the same because they already bind to a model property.

Writes do **not** go here. Every mutation goes through `CommandBridge` so it is
validated, logged to activity, and recorded in command history exactly once,
whether it came from a button or from a voice command. The `*ById` slots exist
only so an edit form can populate itself before submitting a change.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from stc.bridge.base import BridgeObject, guarded
from stc.core.events import Event, EventBus, EventMessage
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory
from stc.models.operation import OperationStatus
from stc.models.project import ProjectStatus
from stc.models.resource import ResourceKind
from stc.models.task import TaskStatus
from stc.services.activity_service import ActivityService
from stc.services.note_service import NoteService
from stc.services.operation_service import OperationService
from stc.services.project_service import ProjectService
from stc.services.resource_service import ResourceService
from stc.services.schedule_service import ScheduleService
from stc.services.search_service import SearchService
from stc.services.task_service import TaskService

_log = get_logger("bridge.data")


class DataBridge(BridgeObject):
    tasksChanged = Signal()
    projectsChanged = Signal()
    scheduleChanged = Signal()
    notesChanged = Signal()
    resourcesChanged = Signal()
    operationsChanged = Signal()
    activityChanged = Signal()
    summaryChanged = Signal()

    def __init__(
        self,
        tasks: TaskService,
        projects: ProjectService,
        schedule: ScheduleService,
        notes: NoteService,
        resources: ResourceService,
        operations: OperationService,
        activity: ActivityService,
        search: SearchService,
        events: EventBus,
    ) -> None:
        super().__init__()
        self._tasks = tasks
        self._projects = projects
        self._schedule = schedule
        self._notes = notes
        self._resources = resources
        self._operations = operations
        self._activity = activity
        self._search = search

        # Services publish facts; the bridge turns them into Qt signals. This
        # is the only wiring needed for the UI to stay current no matter what
        # changed the data — UI, voice, or a scheduled reminder.
        events.subscribe(Event.TASK_CHANGED, self._on_task_changed)
        events.subscribe(Event.PROJECT_CHANGED, self._on_project_changed)
        events.subscribe(Event.SCHEDULE_CHANGED, self._on_schedule_changed)
        events.subscribe(Event.NOTE_CHANGED, self._on_note_changed)
        events.subscribe(Event.RESOURCE_CHANGED, self._on_resource_changed)
        events.subscribe(Event.OPERATION_CHANGED, self._on_operation_changed)
        events.subscribe(Event.ACTIVITY_RECORDED, self._on_activity)

    # --- tasks ---------------------------------------------------------------

    @Slot(result="QVariant")
    @Slot(int, result="QVariant")
    @Slot(int, str, result="QVariant")
    @guarded(default=[])
    def tasks(self, project_id: int = 0, status: str = "") -> list[dict[str, Any]]:
        parsed = TaskStatus(status) if status else None
        found = self._tasks.list(
            project_id=project_id or None,
            status=parsed,
            include_closed=parsed is not None,
        )
        return [task.to_dict() for task in found]

    @Slot(result="QVariant")
    @guarded(default=[])
    def allTasks(self) -> list[dict[str, Any]]:
        """Every task including closed ones — the Tasks page shows all states."""
        return [t.to_dict() for t in self._tasks.list(include_closed=True, limit=500)]

    @Slot(int, result="QVariant")
    @guarded(default={})
    def taskById(self, task_id: int) -> dict[str, Any]:
        return self._tasks.get(task_id).to_dict()

    @Slot(result="QVariant")
    @guarded(default=[])
    def todayTasks(self) -> list[dict[str, Any]]:
        return [task.to_dict() for task in self._tasks.today()]

    @Slot(int, result="QVariant")
    @guarded(default=[])
    def upcomingTasks(self, days: int = 7) -> list[dict[str, Any]]:
        return [task.to_dict() for task in self._tasks.upcoming(days)]

    # --- projects ------------------------------------------------------------

    @Slot(result="QVariant")
    @Slot(str, result="QVariant")
    @guarded(default=[])
    def projects(self, status: str = "") -> list[dict[str, Any]]:
        parsed = ProjectStatus(status) if status else None
        return [project.to_dict() for project in self._projects.list(status=parsed)]

    @Slot(int, result="QVariant")
    @guarded(default={})
    def projectById(self, project_id: int) -> dict[str, Any]:
        return self._projects.get(project_id).to_dict()

    @Slot(result="QVariant")
    @guarded(default=[])
    def projectOptions(self) -> list[dict[str, Any]]:
        """Id/label pairs for the project picker in every form."""
        options = [{"value": 0, "label": "No project"}]
        options.extend(
            {"value": p.id, "label": p.name} for p in self._projects.list()
        )
        return options

    # --- calendar ------------------------------------------------------------

    @Slot(str, result="QVariant")
    @guarded(default=[])
    def eventsOn(self, iso_date: str) -> list[dict[str, Any]]:
        return [event.to_dict() for event in self._schedule.day(date.fromisoformat(iso_date))]

    @Slot(int, int, result="QVariant")
    @guarded(default=[])
    def eventsInMonth(self, year: int, month: int) -> list[dict[str, Any]]:
        return [event.to_dict() for event in self._schedule.month(year, month)]

    @Slot(int, result="QVariant")
    @guarded(default={})
    def eventById(self, event_id: int) -> dict[str, Any]:
        return self._schedule.get(event_id).to_dict()

    @Slot(int, result="QVariant")
    @guarded(default=[])
    def upcomingEvents(self, limit: int = 5) -> list[dict[str, Any]]:
        return [event.to_dict() for event in self._schedule.upcoming(limit)]

    # --- notes ---------------------------------------------------------------

    @Slot(result="QVariant")
    @guarded(default=[])
    def notes(self) -> list[dict[str, Any]]:
        return [note.to_dict() for note in self._notes.list()]

    @Slot(int, result="QVariant")
    @guarded(default={})
    def noteById(self, note_id: int) -> dict[str, Any]:
        return self._notes.get(note_id).to_dict()

    # --- resources -----------------------------------------------------------

    @Slot(result="QVariant")
    @Slot(str, result="QVariant")
    @guarded(default=[])
    def resources(self, kind: str = "") -> list[dict[str, Any]]:
        parsed = ResourceKind(kind) if kind else None
        return [r.to_dict() for r in self._resources.list(kind=parsed)]

    @Slot(int, result="QVariant")
    @guarded(default={})
    def resourceById(self, resource_id: int) -> dict[str, Any]:
        return self._resources.get(resource_id).to_dict()

    # --- operations ----------------------------------------------------------

    @Slot(result="QVariant")
    @Slot(str, result="QVariant")
    @guarded(default=[])
    def operations(self, status: str = "") -> list[dict[str, Any]]:
        parsed = OperationStatus(status) if status else None
        return [o.to_dict() for o in self._operations.list(status=parsed)]

    @Slot(int, result="QVariant")
    @guarded(default={})
    def operationById(self, operation_id: int) -> dict[str, Any]:
        return self._operations.get(operation_id).to_dict()

    @Slot(result="QVariant")
    @guarded(default=[])
    def operationCategories(self) -> list[str]:
        return self._operations.categories()

    @Slot(result="QVariant")
    @guarded(default={})
    def operationSummary(self) -> dict[str, Any]:
        return self._operations.summary()

    # --- activity ------------------------------------------------------------

    @Slot(int, result="QVariant")
    @Slot(int, str, result="QVariant")
    @guarded(default=[])
    def activity(self, limit: int = 50, category: str = "") -> list[dict[str, Any]]:
        parsed = ActivityCategory(category) if category else None
        return [entry.to_dict() for entry in self._activity.recent(limit, parsed)]

    # --- search --------------------------------------------------------------

    @Slot(str, result="QVariant")
    @guarded(default=[])
    def search(self, query: str) -> list[dict[str, Any]]:
        """Palette search. Called per keystroke, so it must stay cheap."""
        return [result.to_dict() for result in self._search.search(query)]

    @Slot(str, result="QVariant")
    @guarded(default={})
    def searchGrouped(self, query: str) -> dict[str, list[dict[str, Any]]]:
        return self._search.grouped(query)

    # --- dashboard -----------------------------------------------------------

    @Property("QVariant", notify=summaryChanged)
    def summary(self) -> dict[str, Any]:
        """Headline counts for the dashboard cards."""
        return {
            "tasks": self._tasks.summary(),
            "projects": self._projects.summary(),
            "upcoming": [e.to_dict() for e in self._schedule.upcoming(3)],
        }

    # --- event handlers ------------------------------------------------------
    # These may be invoked from a worker thread, so each hop goes through
    # `post` before any Qt signal is emitted.

    def _on_task_changed(self, _: EventMessage) -> None:
        self.post(self.tasksChanged.emit)
        self.post(self.summaryChanged.emit)

    def _on_project_changed(self, _: EventMessage) -> None:
        self.post(self.projectsChanged.emit)
        self.post(self.summaryChanged.emit)

    def _on_schedule_changed(self, _: EventMessage) -> None:
        self.post(self.scheduleChanged.emit)
        self.post(self.summaryChanged.emit)

    def _on_note_changed(self, _: EventMessage) -> None:
        self.post(self.notesChanged.emit)

    def _on_resource_changed(self, _: EventMessage) -> None:
        self.post(self.resourcesChanged.emit)

    def _on_operation_changed(self, _: EventMessage) -> None:
        self.post(self.operationsChanged.emit)

    def _on_activity(self, _: EventMessage) -> None:
        self.post(self.activityChanged.emit)
