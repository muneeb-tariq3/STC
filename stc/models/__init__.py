"""Domain entities.

Plain, dependency-free dataclasses. They know how to read themselves from a
``sqlite3.Row`` and how to flatten themselves for the QML boundary, and nothing
else — no persistence, no validation rules, no Qt.

Because this package imports nothing from STC except `stc.core`, every other
layer can depend on it freely.
"""

from stc.models.activity import ActivityCategory, ActivityEntry
from stc.models.command import CommandHistoryEntry, CommandSource, InputMode
from stc.models.event import CalendarEvent, EventKind
from stc.models.note import Note
from stc.models.operation import Operation, OperationStatus
from stc.models.project import Project, ProjectStatus
from stc.models.resource import Resource, ResourceKind
from stc.models.setting import Setting, SettingType
from stc.models.task import Task, TaskPriority, TaskStatus

__all__ = [
    "ActivityCategory",
    "ActivityEntry",
    "CalendarEvent",
    "CommandHistoryEntry",
    "CommandSource",
    "EventKind",
    "InputMode",
    "Note",
    "Operation",
    "OperationStatus",
    "Project",
    "ProjectStatus",
    "Resource",
    "ResourceKind",
    "Setting",
    "SettingType",
    "Task",
    "TaskPriority",
    "TaskStatus",
]
