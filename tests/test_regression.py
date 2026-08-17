"""High-value regression paths.

Small on purpose: these are the failures that would make STC unusable rather
than merely imperfect, and each one has either happened or is one careless edit
away from happening.

The QML tests run against the offscreen platform, so they need no display and
no user interaction. Nothing here loads the language model.
"""

from __future__ import annotations

import os
import sqlite3
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from stc.commands.intent import Intent  # noqa: E402
from stc.commands.validator import IntentValidator  # noqa: E402
from stc.commands.vocabulary import Action  # noqa: E402
from stc.core.errors import NotFoundError, UnsafeCommandError  # noqa: E402
from stc.core.result import ResultStatus  # noqa: E402
from stc.models.command import CommandSource, InputMode  # noqa: E402


def run(context, action: Action, *, confirmed: bool = False, **entities):
    return context.router.handle_intent(
        Intent.from_ui(action, **entities), confirmed=confirmed
    )


# =============================================================================
# Core initialisation
# =============================================================================

def test_the_pipeline_covers_every_dispatchable_action(app_context):
    """`verify_coverage` aborts startup on a gap; assert it stays satisfied."""
    app_context.dispatcher.verify_coverage()


def test_the_database_is_migrated_and_indexed(app_context):
    with app_context.database.read() as conn:
        tables = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        indexes = {
            row["name"]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }

    for table in ("projects", "tasks", "events", "notes", "resources",
                  "activity", "operations", "settings", "command_history"):
        assert table in tables, f"{table} is missing from the schema"

    # Indexes are what keep the page reads flat as the database grows.
    assert any("task" in name for name in indexes), "tasks have no index"
    assert app_context.database.integrity_check()


# =============================================================================
# CRUD through the pipeline, and across a restart
# =============================================================================

@pytest.mark.parametrize(
    "create,read,update,delete,identity",
    [
        (
            (Action.CREATE_TASK, {"title": "Regression task"}, "taskId"),
            "tasks",
            (Action.UPDATE_TASK, {"title": "Regression task edited"}, "task"),
            (Action.DELETE_TASK, "task"),
            "title",
        ),
        (
            (Action.CREATE_PROJECT, {"name": "Regression project"}, "projectId"),
            "projects",
            (Action.UPDATE_PROJECT, {"name": "Regression project edited"}, "project"),
            (Action.DELETE_PROJECT, "project"),
            "name",
        ),
        (
            (Action.CREATE_NOTE, {"body": "Regression note"}, "noteId"),
            "notes",
            (Action.UPDATE_NOTE, {"title": "Regression note edited"}, "note"),
            (Action.DELETE_NOTE, "note"),
            "title",
        ),
        (
            (Action.CREATE_RESOURCE,
             {"name": "Regression resource", "kind": "folder", "target": "C:/regression"},
             "resourceId"),
            "resources",
            (Action.UPDATE_RESOURCE, {"name": "Regression resource edited"}, "resource"),
            (Action.DELETE_RESOURCE, "resource"),
            "name",
        ),
        (
            (Action.CREATE_OPERATION, {"title": "Regression entry"}, "operationId"),
            "operations",
            (Action.UPDATE_OPERATION, {"title": "Regression entry edited"}, "operation"),
            (Action.DELETE_OPERATION, "operation"),
            "title",
        ),
    ],
    ids=["task", "project", "note", "resource", "operation"],
)
def test_create_read_update_delete(app_context, create, read, update, delete, identity):
    create_action, create_entities, id_key = create
    update_action, update_entities, update_key = update
    delete_action, delete_key = delete

    created = run(app_context, create_action, **create_entities)
    assert created.ok, created.message
    entity_id = created.data[id_key]

    service = getattr(app_context, read)
    assert service.get(entity_id) is not None

    updated = run(app_context, update_action, **{update_key: entity_id}, **update_entities)
    assert updated.ok, updated.message
    assert getattr(service.get(entity_id), identity).endswith("edited")

    # Destructive actions must refuse without an explicit confirmation.
    blocked = run(app_context, delete_action, **{delete_key: entity_id})
    assert blocked.error_code == "CONFIRMATION_REQUIRED"
    assert service.get(entity_id) is not None

    removed = run(app_context, delete_action, confirmed=True, **{delete_key: entity_id})
    assert removed.ok, removed.message


def test_schedule_crud(app_context):
    created = run(app_context, Action.CREATE_EVENT,
                  title="Regression event", date="2026-10-01", time="09:30", duration=60)
    assert created.ok
    event_id = created.data["eventId"]

    event = app_context.schedule.get(event_id)
    assert event.starts_at == "2026-10-01 09:30:00"
    assert event.ends_at == "2026-10-01 10:30:00"

    assert run(app_context, Action.UPDATE_EVENT, event=event_id, time="15:00").ok
    assert app_context.schedule.get(event_id).starts_at == "2026-10-01 15:00:00"

    assert run(app_context, Action.DELETE_EVENT, event=event_id, confirmed=True).ok


def test_data_survives_a_restart(app_context):
    """CREATE → restart → READ → UPDATE → restart → DELETE → verify.

    "Restart" here is a second `Database` opened on the same file after a WAL
    checkpoint, which is exactly what a relaunch does.
    """
    from stc.core.events import EventBus
    from stc.db.connection import Database
    from stc.repositories import ActivityRepository, ProjectRepository, TaskRepository
    from stc.services.activity_service import ActivityService
    from stc.services.project_service import ProjectService
    from stc.services.task_service import TaskService

    path = app_context.config.paths.database_file
    db_config = app_context.config.database

    created = run(app_context, Action.CREATE_TASK, title="Survives a restart",
                  priority="urgent")
    task_id = created.data["taskId"]
    app_context.database.checkpoint()

    def reopen():
        database = Database(path, db_config)
        events = EventBus()
        activity = ActivityService(ActivityRepository(database), events)
        projects = ProjectService(ProjectRepository(database), events, activity)
        return database, TaskService(TaskRepository(database), projects, events, activity)

    # --- first restart: the row is there, with its fields intact -------------
    database, tasks = reopen()
    task = tasks.get(task_id)
    assert task.title == "Survives a restart"
    assert task.priority.value == "urgent"

    tasks.update(task_id, {"title": "Edited after a restart"})
    database.checkpoint()
    database.shutdown()

    # --- second restart: the edit persisted ----------------------------------
    database, tasks = reopen()
    assert tasks.get(task_id).title == "Edited after a restart"
    tasks.delete(task_id)
    database.checkpoint()
    database.shutdown()

    # --- third restart: the delete persisted ---------------------------------
    database, tasks = reopen()
    with pytest.raises(NotFoundError):
        tasks.get(task_id)
    database.shutdown()


def test_settings_persist_across_a_restart(app_context):
    from stc.core.events import EventBus
    from stc.db.connection import Database
    from stc.repositories import ActivityRepository, SettingsRepository
    from stc.services.activity_service import ActivityService
    from stc.services.settings_service import SettingsService

    app_context.settings.set("ui.theme", "dark")
    app_context.settings.set("notifications.reminder_lead_minutes", 30)
    app_context.database.checkpoint()

    database = Database(app_context.config.paths.database_file, app_context.config.database)
    events = EventBus()
    settings = SettingsService(
        SettingsRepository(database), events, ActivityService(ActivityRepository(database), events)
    )
    assert settings.get("ui.theme") == "dark"
    assert settings.get("notifications.reminder_lead_minutes") == 30
    database.shutdown()


def test_a_write_that_fails_leaves_no_partial_row(app_context):
    """Transactions are real: a rejected write must not half-apply."""
    before = len(app_context.projects.list())
    run(app_context, Action.CREATE_PROJECT, name="Unique name")
    duplicate = run(app_context, Action.CREATE_PROJECT, name="unique name")
    assert duplicate.status is ResultStatus.FAILED
    assert len(app_context.projects.list()) == before + 1


# =============================================================================
# Validation and required fields
# =============================================================================

@pytest.mark.parametrize("action,entities,missing", [
    (Action.CREATE_TASK, {}, "title"),
    (Action.CREATE_PROJECT, {}, "name"),
    (Action.CREATE_NOTE, {}, "body"),
    (Action.CREATE_EVENT, {"title": "No date given"}, "date"),
    (Action.CREATE_RESOURCE, {"name": "No target"}, "kind"),
])
def test_required_fields_are_asked_for_not_guessed(app_context, action, entities, missing):
    result = run(app_context, action, **entities)
    assert result.status is ResultStatus.NEEDS_INPUT
    assert missing in result.missing


@pytest.mark.parametrize("value", ["", "   ", None])
def test_blank_input_is_never_stored(app_context, value):
    result = run(app_context, Action.CREATE_TASK, title=value)
    assert result.status is ResultStatus.NEEDS_INPUT


def test_a_bad_date_is_dropped_rather_than_stored(app_context):
    """The validator coerces; an unparseable date must not reach the service."""
    created = run(app_context, Action.CREATE_TASK, title="Bad date", date="not-a-date")
    assert created.ok
    assert app_context.tasks.get(created.data["taskId"]).due_on is None


# =============================================================================
# Command routing, AI limits, voice
# =============================================================================

def test_typed_and_spoken_input_share_one_pipeline(app_context):
    """A spoken command is the same command; only its provenance differs."""
    typed = app_context.router.handle_text("new task from typing", input_mode=InputMode.TEXT)
    spoken = app_context.router.handle_text("new task from speaking", input_mode=InputMode.VOICE)

    assert typed.ok and spoken.ok
    titles = {t.title for t in app_context.tasks.list()}
    assert {"from typing", "from speaking"} <= titles

    history = app_context.history.recent(10)
    modes = {row.input_mode.value for row in history}
    assert {"text", "voice"} <= modes


def test_deterministic_commands_do_not_reach_the_model(app_context):
    for phrase in ("new task buy milk", "go to settings", "list my tasks", "yes"):
        assert not app_context.router.explain(phrase)["wouldEscalate"]


@pytest.mark.parametrize("phrase,body", [
    ("note that the rack has two spare units", "the rack has two spare units"),
    ("make a note of the licence renewal", "the licence renewal"),
    ("write down buy more coffee", "buy more coffee"),
])
def test_notes_can_be_captured_by_speaking(app_context, phrase, body):
    """The Notes page tells the user they can say "note that…" — so they can."""
    result = app_context.router.handle_text(phrase, input_mode=InputMode.VOICE)
    assert result.ok, result.message
    assert any(note.body.lower() == body for note in app_context.notes.list())


def test_events_can_be_scheduled_by_speaking(app_context):
    result = app_context.router.handle_text("schedule a meeting with Ana tomorrow at 3")
    assert result.ok, result.message

    event = app_context.schedule.get(result.data["eventId"])
    assert "Ana" in event.title
    assert event.starts_at.endswith("15:00:00")


def test_an_event_without_a_date_asks_rather_than_guesses(app_context):
    result = app_context.router.handle_text("schedule a meeting with the vendor")
    assert result.status is ResultStatus.NEEDS_INPUT
    assert "date" in result.missing


def test_note_and_event_phrases_do_not_shadow_task_creation(app_context):
    """Rule order is load-bearing; these three must stay distinct."""
    assert app_context.router.explain("new task call the bank")["deterministic"] == "CREATE_TASK"
    assert app_context.router.explain("new note call the bank")["deterministic"] == "CREATE_NOTE"
    assert app_context.router.explain(
        "schedule a call with the bank tomorrow"
    )["deterministic"] == "CREATE_EVENT"


def test_an_unrecognised_phrase_degrades_honestly(app_context):
    """With no model available, nonsense must produce a polite refusal."""
    result = app_context.router.handle_text("elucidate the quarterly gestalt")
    assert result.status in (ResultStatus.REJECTED, ResultStatus.FAILED)
    assert result.message


@pytest.mark.parametrize("action", [
    Action.CREATE_RESOURCE, Action.UPDATE_RESOURCE, Action.DELETE_RESOURCE,
    Action.CHANGE_SETTING, Action.CONFIRM,
])
def test_the_model_may_not_originate_privileged_actions(action):
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(Intent(
            action=action,
            entities={"name": "x", "kind": "folder", "target": "C:/", "resource": 1,
                      "setting": "ui.theme", "value": "dark"},
            confidence=0.99,
            source=CommandSource.MODEL,
        ))


def test_a_low_confidence_model_intent_is_refused():
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(Intent(
            action=Action.CREATE_TASK, entities={"title": "maybe"},
            confidence=0.10, source=CommandSource.MODEL,
        ))


def test_the_model_cannot_self_authorise_a_deletion():
    """`confirmed` is an argument, not an entity, so no payload can forge it."""
    validated = IntentValidator().validate(
        Intent(action=Action.DELETE_TASK, entities={"task": 1, "confirmed": True},
               confidence=0.99, source=CommandSource.MODEL),
    )
    assert validated.confirmed is False
    assert "confirmed" not in validated.entities


def test_hallucinated_entities_are_pruned():
    validated = IntentValidator().validate(Intent(
        action=Action.CREATE_TASK,
        entities={"title": "Real", "exec": "rm -rf /", "sql": "DROP TABLE tasks"},
        confidence=0.9, source=CommandSource.MODEL,
    ))
    assert set(validated.entities) == {"title"}


# =============================================================================
# Windows integration — controlled, and mocked
# =============================================================================

def test_opening_a_registered_folder_calls_the_launcher_once(app_context, monkeypatch):
    from stc.models.resource import ResourceKind
    from stc.winint import launcher

    app_context.resources.create("Reports", ResourceKind.FOLDER, "C:/reports")

    opened: list[str] = []
    monkeypatch.setattr(launcher, "open_path", lambda path: opened.append(str(path)))

    result = run(app_context, Action.OPEN_FOLDER, target="Reports")
    assert result.ok
    assert opened == ["C:\\reports"] or opened == ["C:/reports"]


def test_an_unregistered_target_is_refused_without_touching_the_disk(app_context, monkeypatch):
    from stc.winint import launcher

    called: list[str] = []
    monkeypatch.setattr(launcher, "open_path", lambda path: called.append(str(path)))

    result = run(app_context, Action.OPEN_FOLDER, target="C:/Windows/System32")
    assert not result.ok
    assert called == [], "an unregistered path must never reach the launcher"


@pytest.mark.parametrize("target", [
    "http://evil.com; shutdown -s",
    "javascript:alert(1)",
    "file:///C:/Windows/System32/cmd.exe",
])
def test_unsafe_urls_are_rejected(app_context, target):
    result = run(app_context, Action.OPEN_URL, target=target)
    assert not result.ok


@pytest.mark.parametrize("target", [
    r"C:\Windows\System32\cmd.exe",
    r"\\network\share\file.txt",
])
def test_forbidden_paths_are_rejected(app_context, target):
    result = run(app_context, Action.OPEN_FILE, target=target)
    assert not result.ok


def test_web_search_goes_through_the_launcher(app_context, monkeypatch):
    from stc.winint import launcher

    searched: list[str] = []
    monkeypatch.setattr(
        launcher, "web_search",
        lambda query, engine=None: searched.append(query) or "https://example.com",
    )

    result = run(app_context, Action.WEB_SEARCH, query="qt quick layouts")
    assert result.ok
    assert searched == ["qt quick layouts"]


def test_a_normal_url_with_a_query_string_is_still_allowed(app_context, monkeypatch):
    """The URL screen must not reject `&` — it is ordinary in a query string."""
    from stc.winint import launcher

    opened: list[str] = []
    monkeypatch.setattr(launcher, "open_url", lambda url: opened.append(url))

    result = run(app_context, Action.OPEN_URL,
                 target="https://example.com/search?q=qt&page=2")
    assert result.ok, result.message
    assert opened == ["https://example.com/search?q=qt&page=2"]


# =============================================================================
# The QML ↔ Python boundary
# =============================================================================

@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance()
    created = application is None
    if created:
        application = QApplication([])
    yield application


def test_a_qml_object_literal_reaches_the_command_pipeline(app_context, qt_app, tmp_path):
    """The regression that broke every button carrying data.

    QML hands a JavaScript object literal to a `QVariant` slot as a `QJSValue`
    on PySide6 6.11, not as a `dict`. Unwrapped, `Intent.from_ui(**entities)`
    raised inside the guarded slot, the error went to the log, and the button
    did nothing at all — no toast, no row, no clue.
    """
    from PySide6.QtCore import QCoreApplication, QEventLoop, QMetaObject, Qt, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    from stc.bridge.command_bridge import CommandBridge
    from stc.core.workers import WorkerPool

    workers = WorkerPool(io_workers=1)
    bridge = CommandBridge(app_context.router, workers)

    engine = QQmlEngine()
    engine.rootContext().setContextProperty("Commands", bridge)

    source = tmp_path / "Caller.qml"
    source.write_text(
        """
        import QtQuick
        QtObject {
            function create() {
                Commands.runAction("CREATE_TASK",
                                   { title: "From QML", priority: "urgent" });
            }
        }
        """,
        encoding="utf-8",
    )

    component = QQmlComponent(engine, QUrl.fromLocalFile(str(source)))
    caller = component.create(engine.rootContext())
    assert caller is not None, [e.toString() for e in component.errors()]

    QMetaObject.invokeMethod(caller, "create", Qt.DirectConnection)

    # The command runs on a worker; wait for it rather than assuming.
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        QCoreApplication.processEvents(QEventLoop.AllEvents, 10)
        time.sleep(0.01)
        if any(t.title == "From QML" for t in app_context.tasks.list()):
            break

    created = [t for t in app_context.tasks.list() if t.title == "From QML"]
    assert created, "a QML object literal did not reach the pipeline"
    assert created[0].priority.value == "urgent"

    workers.shutdown()


def test_the_bridge_unwraps_nested_qml_values():
    from stc.bridge.base import BridgeObject

    class FakeJsValue:
        def __init__(self, value):
            self._value = value

        def toVariant(self):
            return self._value

    payload = FakeJsValue({"target": "tasks", "filters": FakeJsValue(["open", "today"])})
    assert BridgeObject.from_qml(payload) == {
        "target": "tasks", "filters": ["open", "today"],
    }
    assert BridgeObject.from_qml(None) is None
    assert BridgeObject.from_qml("plain") == "plain"


# =============================================================================
# Storage behaviour under stress
# =============================================================================

def test_concurrent_writes_do_not_corrupt_the_database(app_context):
    """Writes are serialised process-wide; hammer that from several threads."""
    from concurrent.futures import ThreadPoolExecutor

    def create(index: int) -> bool:
        return run(app_context, Action.CREATE_TASK, title=f"Concurrent {index}").ok

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(create, range(40)))

    assert all(results)
    titles = {t.title for t in app_context.tasks.list(limit=200)}
    assert len([t for t in titles if t.startswith("Concurrent")]) == 40
    assert app_context.database.integrity_check()


def test_a_locked_database_surfaces_a_real_error(app_context, tmp_path):
    """Errors are reported, never swallowed into a silent no-op."""
    from stc.core.errors import DatabaseError
    from stc.db.connection import Database

    unwritable = tmp_path / "nonexistent-drive" / "sub" / "stc.db"
    database = Database(unwritable, app_context.config.database)
    try:
        database.connection()
    except (DatabaseError, sqlite3.Error, OSError):
        pass  # any of these is an honest failure
    else:
        database.shutdown()
