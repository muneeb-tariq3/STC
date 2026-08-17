"""Shared test fixtures.

Every test runs against a throwaway data directory, so no test can touch a
real user profile. `STC_DEV_DATA` is set before `stc.core.paths` is imported
because `app_paths()` caches its result for the process.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest


@pytest.fixture(scope="session", autouse=True)
def isolated_data_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="stc-tests-"))
    os.environ["STC_DEV_DATA"] = str(root)
    return root


@pytest.fixture()
def app_context(isolated_data_root, tmp_path, monkeypatch):
    """A fully wired command pipeline backed by a fresh database.

    Built the same way `stc.app` builds it, minus Qt — which is the point:
    the whole application core must be exercisable with no UI present.
    """
    monkeypatch.setenv("STC_DEV_DATA", str(tmp_path))

    from stc.core import paths as paths_module

    paths_module.app_paths.cache_clear()

    from stc.commands.dispatcher import CommandDispatcher
    from stc.commands.handlers import build_handlers
    from stc.commands.resolver import DeterministicResolver
    from stc.commands.router import CommandRouter
    from stc.commands.validator import IntentValidator
    from stc.core.config import load_config
    from stc.core.container import ServiceContainer
    from stc.core.events import EventBus
    from stc.db.connection import Database
    from stc.db.migrator import Migrator
    from stc.intelligence.responses import ResponseComposer
    from stc.repositories import (
        ActivityRepository,
        CommandHistoryRepository,
        EventRepository,
        NoteRepository,
        OperationRepository,
        ProjectRepository,
        ResourceRepository,
        SettingsRepository,
        TaskRepository,
    )
    from stc.services.activity_service import ActivityService
    from stc.services.note_service import NoteService
    from stc.services.notification_service import NotificationService
    from stc.services.operation_service import OperationService
    from stc.services.project_service import ProjectService
    from stc.services.reminder_service import ReminderService
    from stc.services.resource_service import ResourceService
    from stc.services.schedule_service import ScheduleService
    from stc.services.search_service import SearchService
    from stc.services.settings_service import SettingsService
    from stc.services.system_service import SystemService
    from stc.services.task_service import TaskService

    config = load_config()
    database = Database(config.paths.database_file, config.database)
    Migrator(database).migrate()

    events = EventBus()
    activity = ActivityService(ActivityRepository(database), events)
    settings = SettingsService(SettingsRepository(database), events, activity)
    settings.ensure_defaults()
    projects = ProjectService(ProjectRepository(database), events, activity)
    tasks = TaskService(TaskRepository(database), projects, events, activity)
    schedule = ScheduleService(EventRepository(database), tasks, events, activity)
    notes = NoteService(NoteRepository(database), events, activity)
    resources = ResourceService(ResourceRepository(database), events, activity)
    search = SearchService(
        ProjectRepository(database), TaskRepository(database),
        NoteRepository(database), ResourceRepository(database),
    )
    operations = OperationService(
        OperationRepository(database), projects, events, activity
    )
    system = SystemService(config.windows, config.paths, resources, settings, activity)
    notifications = NotificationService(events)
    reminders = ReminderService(schedule, tasks, notifications, settings)

    dispatcher = CommandDispatcher(ServiceContainer())
    dispatcher.register_all(
        build_handlers(
            tasks=tasks, projects=projects, schedule=schedule, notes=notes,
            resources=resources, operations=operations,
            search=search, settings=settings, system=system,
        )
    )
    dispatcher.verify_coverage()

    router = CommandRouter(
        DeterministicResolver(), IntentValidator(), dispatcher,
        CommandHistoryRepository(database), events,
        intelligence=None, responder=ResponseComposer("boss"),
    )

    class Context:
        pass

    context = Context()
    context.config = config
    context.database = database
    context.events = events
    context.router = router
    context.dispatcher = dispatcher
    context.tasks = tasks
    context.projects = projects
    context.schedule = schedule
    context.notes = notes
    context.resources = resources
    context.operations = operations
    context.settings = settings
    context.system = system
    context.search = search
    context.notifications = notifications
    context.reminders = reminders
    context.activity = activity
    context.history = CommandHistoryRepository(database)

    yield context

    database.shutdown()
    paths_module.app_paths.cache_clear()
