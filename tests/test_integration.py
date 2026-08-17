"""Cross-subsystem integration.

These cover the seams — the places where two correct components can still be
wired together wrongly, and where a unit test on either side would pass.
"""

from __future__ import annotations

from dataclasses import fields

import pytest

from stc.commands.intent import Intent
from stc.commands.vocabulary import Action
from stc.core.config import AppConfig
from stc.models.resource import ResourceKind
from stc.services.settings_service import REGISTRY


def run(context, action: Action, *, confirmed: bool = False, **entities):
    return context.router.handle_intent(
        Intent.from_ui(action, **entities), confirmed=confirmed
    )


# --- settings reach the runtime ----------------------------------------------

def test_every_runtime_setting_maps_to_a_real_config_field():
    """The Settings page writes to SQLite; the services read the config objects.

    `Application._RUNTIME_SETTINGS` is the bridge between the two. A typo in
    either half would leave a switch that persists happily and changes nothing,
    which is the worst kind of broken — so both halves are checked here.
    """
    from stc.app import Application

    config = AppConfig()
    for key, (section, field_name) in Application._RUNTIME_SETTINGS.items():
        assert key in REGISTRY, f"{key} is not a registered setting"
        assert hasattr(config, section), f"AppConfig has no section {section}"
        known = {f.name for f in fields(getattr(config, section))}
        assert field_name in known, f"{section} has no field {field_name}"


def test_runtime_setting_types_match_their_config_fields():
    """A registry default of the wrong type would silently corrupt the config."""
    from stc.app import Application

    config = AppConfig()
    for key, (section, field_name) in Application._RUNTIME_SETTINGS.items():
        registry_default = REGISTRY[key].default
        config_default = getattr(getattr(config, section), field_name)
        assert type(registry_default) is type(config_default), (
            f"{key} defaults to {type(registry_default).__name__} but "
            f"{section}.{field_name} is {type(config_default).__name__}"
        )


def test_settings_service_refuses_unregistered_keys(app_context):
    from stc.core.errors import ValidationError

    with pytest.raises(ValidationError):
        app_context.settings.set("ai.secret_backdoor", True)


# --- resources are opened by the right handle --------------------------------

def test_web_resources_are_opened_by_address_not_by_name(app_context):
    """OPEN_URL resolves nothing, so a site must carry its actual address.

    Files, folders and applications are the opposite: they must travel by name
    so the handler re-checks them against the resource allow-list.
    """
    app_context.resources.create(
        "Status board", ResourceKind.URL, "https://example.com/board"
    )
    app_context.resources.create("Design folder", ResourceKind.FOLDER, "C:/work/design")

    by_category = {r.title: r for r in app_context.search.search("board")}
    assert by_category["Status board"].action == "OPEN_URL"
    assert by_category["Status board"].payload["target"] == "https://example.com/board"

    folder = next(r for r in app_context.search.search("Design") if r.category == "Resources")
    assert folder.action == "OPEN_FOLDER"
    assert folder.payload["target"] == "Design folder"


def test_opening_an_unregistered_folder_is_refused(app_context):
    """The allow-list is the whole point: an unknown name must not be probed."""
    result = run(app_context, Action.OPEN_FOLDER, target="somewhere nobody registered")
    assert not result.ok
    assert "don't know" in result.message.lower() or "turned off" in result.message.lower()


# --- backup, restore, export, import -----------------------------------------

@pytest.fixture()
def backups(app_context):
    from stc.services.backup_service import BackupService

    return BackupService(app_context.database, app_context.config.paths, app_context.activity)


def test_backup_and_restore_round_trip(app_context, backups):
    run(app_context, Action.CREATE_PROJECT, name="Before the backup")
    snapshot = backups.create_backup("test")
    assert snapshot.exists()

    run(app_context, Action.CREATE_PROJECT, name="After the backup")
    assert len(app_context.projects.list()) == 2

    backups.restore_backup(snapshot)
    names = [p.name for p in app_context.projects.list()]
    assert names == ["Before the backup"]

    # Restoring is itself recoverable: a pre-restore copy is always taken.
    assert any(entry["name"].startswith("pre-restore") for entry in backups.list_backups())


def test_restoring_a_file_that_is_not_a_backup_is_refused(app_context, backups, tmp_path):
    junk = tmp_path / "notes.txt"
    junk.write_text("this is not a database", encoding="utf-8")

    from stc.core.errors import ValidationError

    with pytest.raises(ValidationError):
        backups.restore_backup(junk)


def test_export_import_is_additive(app_context, backups):
    run(app_context, Action.CREATE_PROJECT, name="Exported project")
    run(app_context, Action.CREATE_NOTE, body="Exported note")

    document = backups.export_json()
    assert document.exists()

    added = backups.import_json(document)
    assert added["projects"] >= 0

    # Import never destroys: the original rows are still there afterwards.
    assert any(p.name == "Exported project" for p in app_context.projects.list())
    assert any(n.body == "Exported note" for n in app_context.notes.list())


# --- the bridge's failure behaviour ------------------------------------------

def test_guarded_returns_the_declared_default_on_failure():
    """A failed read must hand QML an empty collection, not `undefined`.

    QML binds `Data.tasks().length`; `undefined` there turns a recoverable
    database error into a broken page.
    """
    from stc.bridge.base import BridgeObject, guarded

    class Fake(BridgeObject):
        @guarded(default=[])
        def rows(self):
            raise RuntimeError("database is on fire")

        @guarded(default={})
        def mapping(self):
            raise RuntimeError("database is still on fire")

        @guarded
        def bare(self):
            raise RuntimeError("and again")

    fake = Fake()
    assert fake.rows() == []
    assert fake.mapping() == {}
    assert fake.bare() is None

    # Each failure gets a fresh container, so one caller cannot poison the next.
    first = fake.rows()
    first.append("leaked")
    assert fake.rows() == []


# --- the pipeline stays deterministic where it claims to ---------------------

def test_common_phrases_never_reach_the_model(app_context):
    """Every phrase here must resolve on the fast path.

    This is the promise that keeps STC usable with no model installed, and it
    is easy to break by reordering a rule.
    """
    phrases = [
        "new task call the bank tomorrow",
        "go to projects",
        "open settings",
        "list my tasks",
        "create project Apollo",
        "search the web for qt quick",
        "complete task call the bank",
        "yes",
        "cancel",
    ]
    for phrase in phrases:
        explained = app_context.router.explain(phrase)
        assert not explained["wouldEscalate"], f"{phrase!r} would escalate to the model"
