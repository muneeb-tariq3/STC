"""End-to-end tests for the command pipeline.

These are the tests that matter most in the foundation: they assert the two
architectural guarantees the whole design rests on — the deterministic-first
policy, and the closed vocabulary.
"""

from __future__ import annotations

import pytest

from stc.commands.intent import Intent
from stc.commands.validator import IntentValidator
from stc.commands.vocabulary import MODEL_ALLOWED, SPECS, Action, parse_action
from stc.core.errors import MissingEntityError, UnsafeCommandError
from stc.core.result import ResultStatus
from stc.models.command import CommandSource

# --- deterministic-first ----------------------------------------------------

# Every phrase here MUST resolve without the model. If one of these starts
# escalating, the resolver has regressed and inference cost has silently gone up.
DETERMINISTIC_PHRASES = [
    ("hey titan", Action.ASSISTANT_ACTIVATED),
    ("create a project called Apollo", Action.CREATE_PROJECT),
    ("add a task to call the bank", Action.CREATE_TASK),
    ("new task finish the report tomorrow", Action.CREATE_TASK),
    ("list my tasks", Action.LIST_TASKS),
    ("show me all projects", Action.LIST_PROJECTS),
    ("go to projects", Action.NAVIGATE),
    ("open settings", Action.NAVIGATE),
    ("open chrome", Action.OPEN_APPLICATION),
    ("close spotify", Action.CLOSE_APPLICATION),
    ("search the web for python", Action.WEB_SEARCH),
    ("open https://example.com", Action.OPEN_URL),
    ("cancel", Action.CANCEL),
]


@pytest.mark.parametrize("phrase,expected", DETERMINISTIC_PHRASES)
def test_resolves_without_the_model(app_context, phrase, expected):
    explained = app_context.router.explain(phrase)
    assert explained["wouldEscalate"] is False, f"{phrase!r} escalated to the SLM"
    assert explained["deterministic"] == expected.value


def test_navigation_beats_application_launch(app_context):
    """"open settings" is an in-app page, not a program called "settings"."""
    explained = app_context.router.explain("open settings")
    assert explained["deterministic"] == Action.NAVIGATE.value
    assert explained["entities"]["target"] == "settings"


def test_unparseable_input_degrades_without_a_model(app_context):
    result = app_context.router.handle_text("mumble something indistinct please")
    assert result.status is ResultStatus.REJECTED
    assert result.error_code == "UNSAFE_COMMAND"


# --- entity extraction ------------------------------------------------------

def test_extracts_date_and_time_and_strips_them_from_the_title(app_context):
    result = app_context.router.handle_text("add a task to submit the invoice tomorrow at 5pm")
    assert result.ok
    task = app_context.tasks.get(result.data["taskId"])
    assert task.title == "submit the invoice"
    assert task.due_time == "17:00"
    assert task.due_on is not None


def test_extracts_priority(app_context):
    result = app_context.router.handle_text("new task call the bank urgent")
    assert result.ok
    task = app_context.tasks.get(result.data["taskId"])
    assert task.priority.value == "urgent"
    assert "urgent" not in task.title.lower()


@pytest.mark.parametrize("phrase,key,expected", [
    ("create a project called Infrastructure Migration", "name", "Infrastructure Migration"),
    ("add a task to finish the STC presentation", "title", "finish the STC presentation"),
    ("new task email Muneeb about the Q4 Budget", "title", "email Muneeb about the Q4 Budget"),
    ("search the web for Qwen3 GGUF", "query", "Qwen3 GGUF"),
])
def test_user_capitalisation_is_preserved(app_context, phrase, key, expected):
    """Matching runs on lowercased text; the stored value must not be."""
    explained = app_context.router.explain(phrase)
    assert explained["entities"][key] == expected


def test_missing_entity_asks_rather_than_guessing(app_context):
    intent = Intent(action=Action.CREATE_TASK, entities={})
    with pytest.raises(MissingEntityError) as excinfo:
        IntentValidator().validate(intent)
    assert excinfo.value.missing == ["title"]


def test_needs_input_result_names_what_is_missing(app_context):
    result = app_context.router.handle_intent(Intent.from_ui(Action.CREATE_TASK))
    assert result.status is ResultStatus.NEEDS_INPUT
    assert result.missing == ["title"]


# --- the closed vocabulary --------------------------------------------------

def test_unknown_action_is_rejected():
    assert parse_action("RM_RF_SLASH") is Action.UNKNOWN
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(Intent(action=Action.UNKNOWN))


def test_every_dispatchable_action_has_a_handler(app_context):
    # verify_coverage() raises if not; calling it here makes the guarantee an
    # explicit assertion rather than a side effect of startup.
    app_context.dispatcher.verify_coverage()


def test_model_cannot_change_settings():
    """CHANGE_SETTING is marked model_allowed=False and must stay that way."""
    assert Action.CHANGE_SETTING not in MODEL_ALLOWED
    intent = Intent(
        action=Action.CHANGE_SETTING,
        entities={"setting": "system.allow_app_launch", "value": True},
        confidence=0.99,
        source=CommandSource.MODEL,
    )
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(intent)


def test_low_confidence_model_output_is_rejected():
    intent = Intent(
        action=Action.DELETE_TASK, entities={"task": "something"},
        confidence=0.1, source=CommandSource.MODEL,
    )
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(intent)


def test_unknown_entities_are_dropped_not_passed_through():
    intent = Intent(
        action=Action.CREATE_TASK,
        entities={"title": "Real", "command": "rm -rf /", "__proto__": "x"},
    )
    validated = IntentValidator().validate(intent)
    assert set(validated.entities) == {"title"}


# --- safety -----------------------------------------------------------------

@pytest.mark.parametrize("target", [
    "file:///c:/windows/system32/cmd.exe",
    "javascript:alert(1)",
    "ftp://example.com/x",
])
def test_non_web_url_schemes_are_refused(target):
    intent = Intent(action=Action.OPEN_URL, entities={"target": target})
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(intent)


@pytest.mark.parametrize("target", [
    r"C:\Windows\System32",
    r"\\server\share\secrets",
    r"C:\$Recycle.Bin",
])
def test_forbidden_paths_are_refused(target):
    intent = Intent(action=Action.OPEN_FOLDER, entities={"target": target})
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(intent)


def test_shell_metacharacters_are_refused():
    intent = Intent(action=Action.OPEN_APPLICATION, entities={"target": "chrome & del *.*"})
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(intent)


def test_destructive_action_requires_confirmation(app_context):
    created = app_context.router.handle_text("add a task to shred the evidence")
    assert created.ok

    blocked = app_context.router.handle_text("delete the task shred the evidence")
    assert blocked.status is ResultStatus.REJECTED
    assert blocked.error_code == "CONFIRMATION_REQUIRED"
    assert app_context.tasks.get(created.data["taskId"]) is not None

    confirmed = app_context.router.handle_text(
        "delete the task shred the evidence", confirmed=True
    )
    assert confirmed.ok


@pytest.mark.parametrize("phrase,expected", [
    ("yes", Action.CONFIRM),
    ("go ahead", Action.CONFIRM),
    ("confirm", Action.CONFIRM),
    ("no", Action.CANCEL),
    ("never mind", Action.CANCEL),
])
def test_spoken_confirmation_words_resolve_deterministically(app_context, phrase, expected):
    """Voice confirmation must never depend on the model being loaded."""
    explained = app_context.router.explain(phrase)
    assert explained["wouldEscalate"] is False
    assert explained["deterministic"] == expected.value


def test_confirm_is_never_model_allowed():
    """CONFIRM authorises destructive actions, so the model may not emit it."""
    assert Action.CONFIRM not in MODEL_ALLOWED
    intent = Intent(
        action=Action.CONFIRM, confidence=0.99, source=CommandSource.MODEL,
    )
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(intent)


def test_confirmation_words_must_be_the_whole_utterance(app_context):
    """"yes, and delete the other one too" must not read as a bare approval."""
    explained = app_context.router.explain("yes and also delete the other one")
    assert explained["deterministic"] != Action.CONFIRM.value


def test_confirm_only_reports_approval(app_context):
    """The handler reports; it cannot apply an approval by itself."""
    result = app_context.router.handle_text("yes")
    assert result.ok
    assert result.data.get("confirm") is True


def test_confirmation_cannot_come_from_entities():
    """`_confirmed` is not a declared entity, so it is stripped by the
    validator — a model cannot self-authorise a deletion."""
    intent = Intent(
        action=Action.DELETE_TASK,
        entities={"task": "anything", "_confirmed": True},
        source=CommandSource.MODEL, confidence=0.99,
    )
    validated = IntentValidator().validate(intent)
    assert validated.confirmed is False
    assert "_confirmed" not in validated.entities


# --- history ----------------------------------------------------------------

def test_every_command_is_recorded(app_context):
    before = len(app_context.history.recent(limit=100))
    app_context.router.handle_text("list my tasks")
    app_context.router.handle_text("total gibberish xyzzy")
    after = app_context.history.recent(limit=100)
    assert len(after) == before + 2
    assert after[0].source.value in ("deterministic", "model", "ui")


def test_vocabulary_specs_are_self_consistent():
    for action, spec in SPECS.items():
        assert action is spec.action
        assert not set(spec.required) & set(spec.optional), (
            f"{action.value}: an entity is both required and optional"
        )
    assert Action.UNKNOWN not in SPECS
