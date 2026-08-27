"""Business logic.

Services are where the application's rules live. They own validation beyond
"is this well-formed", they coordinate repositories, they emit events, and they
record activity. A service is the only thing allowed to call a repository.

Rules for this package:

* A service never imports `stc.bridge` or anything Qt. It must be usable and
  testable with no UI present.
* A service never talks to another layer's internals — it calls other services
  or its own repositories.
* Anything that leaves the machine's own process space (launching an app,
  opening a URL) goes through `SystemService`, which is the single audited
  choke point for Windows integration.
"""

from stc.services.activity_service import ActivityService
from stc.services.backup_service import BackupService
from stc.services.intelligence_service import IntelligenceService
from stc.services.note_service import NoteService
from stc.services.notification_service import NotificationService
from stc.services.operation_service import OperationService
from stc.services.project_service import ProjectService
from stc.services.reminder_service import ReminderService
from stc.services.research_service import ResearchService
from stc.services.resource_service import ResourceService
from stc.services.schedule_service import ScheduleService
from stc.services.search_service import SearchService
from stc.services.settings_service import SettingsService
from stc.services.system_service import SystemService
from stc.services.task_service import TaskService
from stc.services.voice_service import VoiceService

__all__ = [
    "ActivityService",
    "BackupService",
    "IntelligenceService",
    "NoteService",
    "NotificationService",
    "OperationService",
    "ProjectService",
    "ReminderService",
    "ResearchService",
    "ResourceService",
    "ScheduleService",
    "SearchService",
    "SettingsService",
    "SystemService",
    "TaskService",
    "VoiceService",
]
