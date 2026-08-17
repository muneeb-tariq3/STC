"""CRUD through the command pipeline.

These exercise the path the Tasks and Projects pages actually use: a UI-issued
`Intent` carrying an integer id, validated and dispatched exactly like a spoken
command. They are the regression net for manual create/edit/delete.
"""

from __future__ import annotations

import pytest

from stc.commands.intent import Intent
from stc.commands.validator import IntentValidator
from stc.commands.vocabulary import MODEL_ALLOWED, Action
from stc.core.errors import UnsafeCommandError
from stc.core.result import ResultStatus
from stc.models.command import CommandSource


def run(context, action: Action, *, confirmed: bool = False, **entities):
    """Issue a UI intent the way `CommandBridge.runAction` does."""
    return context.router.handle_intent(
        Intent.from_ui(action, **entities), confirmed=confirmed
    )


# --- tasks ------------------------------------------------------------------

def test_task_create_edit_complete_delete(app_context):
    created = run(app_context, Action.CREATE_TASK,
                  title="Draft the Q4 brief", priority="high")
    assert created.ok
    task_id = created.data["taskId"]

    updated = run(app_context, Action.UPDATE_TASK,
                  task=task_id, title="Draft the Q4 brief v2", priority="urgent")
    assert updated.ok
    task = app_context.tasks.get(task_id)
    assert task.title == "Draft the Q4 brief v2"
    assert task.priority.value == "urgent"

    done = run(app_context, Action.COMPLETE_TASK, task=task_id)
    assert done.ok
    assert app_context.tasks.get(task_id).status.value == "done"

    # Reopening is an UPDATE back to todo — the page's checkbox toggle.
    reopened = run(app_context, Action.UPDATE_TASK, task=task_id, status="todo")
    assert reopened.ok
    assert app_context.tasks.get(task_id).status.value == "todo"

    blocked = run(app_context, Action.DELETE_TASK, task=task_id)
    assert blocked.status is ResultStatus.REJECTED
    assert blocked.error_code == "CONFIRMATION_REQUIRED"
    assert app_context.tasks.get(task_id) is not None

    deleted = run(app_context, Action.DELETE_TASK, task=task_id, confirmed=True)
    assert deleted.ok


def test_task_assigned_to_project_updates_progress(app_context):
    project = run(app_context, Action.CREATE_PROJECT, name="Migration")
    project_id = project.data["projectId"]

    first = run(app_context, Action.CREATE_TASK, title="Plan", project=project_id)
    run(app_context, Action.CREATE_TASK, title="Execute", project=project_id)
    assert app_context.projects.get(project_id).progress == 0

    run(app_context, Action.COMPLETE_TASK, task=first.data["taskId"])
    assert app_context.projects.get(project_id).progress == 50


def test_task_form_rejects_a_blank_title(app_context):
    result = run(app_context, Action.CREATE_TASK, title="   ")
    assert result.status is ResultStatus.NEEDS_INPUT
    assert result.missing == ["title"]


# --- projects ---------------------------------------------------------------

def test_project_create_edit_archive_delete(app_context):
    created = run(app_context, Action.CREATE_PROJECT,
                  name="Security Audit", description="Annual review")
    assert created.ok
    project_id = created.data["projectId"]

    updated = run(app_context, Action.UPDATE_PROJECT,
                  project=project_id, name="Security Audit 2026", status="on_hold")
    assert updated.ok
    project = app_context.projects.get(project_id)
    assert project.name == "Security Audit 2026"
    assert project.status.value == "on_hold"

    archived = run(app_context, Action.UPDATE_PROJECT,
                   project=project_id, status="archived")
    assert archived.ok
    assert app_context.projects.get(project_id).status.value == "archived"

    # Archived projects are excluded from the default list but still exist.
    assert all(p.id != project_id for p in app_context.projects.list())

    restored = run(app_context, Action.UPDATE_PROJECT,
                   project=project_id, status="active")
    assert restored.ok

    blocked = run(app_context, Action.DELETE_PROJECT, project=project_id)
    assert blocked.error_code == "CONFIRMATION_REQUIRED"

    deleted = run(app_context, Action.DELETE_PROJECT,
                  project=project_id, confirmed=True)
    assert deleted.ok


def test_deleting_a_project_keeps_its_tasks(app_context):
    """ON DELETE SET NULL: losing a project must not destroy logged work."""
    project = run(app_context, Action.CREATE_PROJECT, name="Doomed")
    project_id = project.data["projectId"]
    task = run(app_context, Action.CREATE_TASK, title="Survivor", project=project_id)
    task_id = task.data["taskId"]

    run(app_context, Action.DELETE_PROJECT, project=project_id, confirmed=True)

    survivor = app_context.tasks.get(task_id)
    assert survivor is not None
    assert survivor.project_id is None


def test_duplicate_project_name_is_refused(app_context):
    run(app_context, Action.CREATE_PROJECT, name="Unique")
    again = run(app_context, Action.CREATE_PROJECT, name="unique")
    assert again.status is ResultStatus.FAILED


# --- notes / events / resources ---------------------------------------------

def test_note_crud(app_context):
    created = run(app_context, Action.CREATE_NOTE, body="Remember the milk")
    assert created.ok
    note_id = created.data["noteId"]

    updated = run(app_context, Action.UPDATE_NOTE, note=note_id, title="Groceries")
    assert updated.ok
    assert app_context.notes.get(note_id).title == "Groceries"

    assert run(app_context, Action.DELETE_NOTE, note=note_id).error_code == "CONFIRMATION_REQUIRED"
    assert run(app_context, Action.DELETE_NOTE, note=note_id, confirmed=True).ok


def test_event_crud_keeps_the_untouched_half_of_the_slot(app_context):
    created = run(app_context, Action.CREATE_EVENT,
                  title="Design review", date="2026-09-01", time="14:00")
    assert created.ok
    event_id = created.data["eventId"]
    assert app_context.schedule.get(event_id).starts_at.startswith("2026-09-01 14:00")

    # Moving the day alone must not reset the hour.
    moved = run(app_context, Action.UPDATE_EVENT, event=event_id, date="2026-09-03")
    assert moved.ok
    assert app_context.schedule.get(event_id).starts_at.startswith("2026-09-03 14:00")

    renamed = run(app_context, Action.UPDATE_EVENT, event=event_id, title="Design review II")
    assert renamed.ok
    assert app_context.schedule.get(event_id).title == "Design review II"

    assert run(app_context, Action.DELETE_EVENT, event=event_id, confirmed=True).ok


def test_resource_crud_and_model_prohibition(app_context):
    created = run(app_context, Action.CREATE_RESOURCE,
                  name="Design folder", kind="folder", target="C:/work/design")
    assert created.ok
    resource_id = created.data["resourceId"]

    updated = run(app_context, Action.UPDATE_RESOURCE,
                  resource=resource_id, name="Design assets")
    assert updated.ok
    assert app_context.resources.get(resource_id).name == "Design assets"

    # Resources are the OPEN_* allow-list, so the model may never add one.
    for action in (Action.CREATE_RESOURCE, Action.UPDATE_RESOURCE, Action.DELETE_RESOURCE):
        assert action not in MODEL_ALLOWED
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(Intent(
            action=Action.CREATE_RESOURCE,
            entities={"name": "x", "kind": "folder", "target": "C:/"},
            confidence=0.99, source=CommandSource.MODEL,
        ))


# --- operations log ---------------------------------------------------------

def test_operation_crud_and_exact_money(app_context):
    created = run(app_context, Action.CREATE_OPERATION,
                  title="Server renewal", category="Infra",
                  amount="-1200.10", currency="USD", status="completed",
                  date="2026-08-01")
    assert created.ok
    operation_id = created.data["operationId"]

    operation = app_context.operations.get(operation_id)
    # Stored as exact signed minor units, never a float.
    assert operation.amount_minor == -120010
    assert operation.amount_display == "-USD 1,200.10"

    updated = run(app_context, Action.UPDATE_OPERATION,
                  operation=operation_id, status="pending", amount="0.30")
    assert updated.ok
    assert app_context.operations.get(operation_id).amount_minor == 30

    assert run(app_context, Action.DELETE_OPERATION,
               operation=operation_id, confirmed=True).ok


def test_operation_totals_are_exact_over_many_rows(app_context):
    """0.10 + 0.20 in binary floating point is not 0.30; minor units are."""
    for _ in range(3):
        run(app_context, Action.CREATE_OPERATION, title="Inflow", amount="0.10")
    summary = app_context.operations.summary()
    assert summary["inflowMinor"] == 30
    assert summary["net"] == 0.30


def test_operation_list_action(app_context):
    run(app_context, Action.CREATE_OPERATION, title="One", status="pending")
    run(app_context, Action.CREATE_OPERATION, title="Two", status="completed")

    listed = run(app_context, Action.LIST_OPERATIONS)
    assert listed.ok
    assert listed.data["count"] == 2

    filtered = run(app_context, Action.LIST_OPERATIONS, status="completed")
    assert filtered.data["count"] == 1


# --- id handling ------------------------------------------------------------

def test_numeric_string_ids_from_qml_are_treated_as_ids(app_context):
    """QML hands numbers through as strings; a title lookup would miss."""
    created = run(app_context, Action.CREATE_TASK, title="Numbered")
    task_id = created.data["taskId"]

    updated = run(app_context, Action.UPDATE_TASK,
                  task=str(task_id), title="Renamed by string id")
    assert updated.ok
    assert app_context.tasks.get(task_id).title == "Renamed by string id"
