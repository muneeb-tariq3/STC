"""Data access.

Every SQL statement in STC lives in this package. Services call repository
methods; they never build queries themselves, and QML never reaches this layer
at all.

Repositories are deliberately thin: parameter binding, row mapping, and nothing
more. Business rules (what makes a task valid, what happens when a project is
archived) belong in `stc.services`.
"""

from stc.repositories.activity_repository import ActivityRepository
from stc.repositories.command_repository import CommandHistoryRepository
from stc.repositories.event_repository import EventRepository
from stc.repositories.note_repository import NoteRepository
from stc.repositories.operation_repository import OperationRepository
from stc.repositories.project_repository import ProjectRepository
from stc.repositories.resource_repository import ResourceRepository
from stc.repositories.settings_repository import SettingsRepository
from stc.repositories.task_repository import TaskRepository

__all__ = [
    "ActivityRepository",
    "CommandHistoryRepository",
    "EventRepository",
    "NoteRepository",
    "OperationRepository",
    "ProjectRepository",
    "ResourceRepository",
    "SettingsRepository",
    "TaskRepository",
]
