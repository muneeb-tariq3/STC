"""The Assistant Usage & Commands page, and the catalogue behind it.

The page makes claims: *this phrasing works*, *this one is answered without a
model*, *this one asks before it deletes*. A page that makes claims needs tests
that check them against the real pipeline, or it is documentation that drifts.

So every rule-routed example here is resolved through the actual
`DeterministicResolver` and must produce the action printed beside it, and
every model-routed example must genuinely fail to resolve — otherwise the
"Local model" badge is telling the user something untrue.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from stc.commands.catalogue import EXAMPLES, Category, catalogue, categories
from stc.commands.normalizer import normalize
from stc.commands.resolver import DeterministicResolver
from stc.commands.vocabulary import DISPATCHABLE, MODEL_ALLOWED, Action, spec_for

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
PAGE = UI / "Stc" / "Pages" / "CommandsPage.qml"


# --- the catalogue tells the truth ------------------------------------------

@pytest.mark.parametrize(
    "example", [e for e in EXAMPLES if e.by_rule], ids=lambda e: e.text
)
def test_a_rule_routed_example_really_is_matched_by_rule(example):
    """The "By rule" badge is a promise that no model is needed.

    This is the test that stops the page becoming a wish list: if a resolver
    rule is tightened and one of these phrasings stops matching, the example
    is now advertising a model round-trip as instant, and the suite says so.
    """
    resolver = DeterministicResolver()
    intent = resolver.resolve(normalize(example.text), raw_input=example.text)

    assert intent is not None, (
        f"{example.text!r} is listed as matched by rule but the resolver abstains"
    )
    assert intent.action is example.action, (
        f"{example.text!r} resolves to {intent.action.value}, "
        f"not the {example.action.value} the page claims"
    )


@pytest.mark.parametrize(
    "example", [e for e in EXAMPLES if not e.by_rule], ids=lambda e: e.text
)
def test_a_model_routed_example_really_does_need_the_model(example):
    """The converse. An example advertised as needing the model but answered
    by a rule would understate what STC does without one."""
    resolver = DeterministicResolver()
    assert resolver.resolve(normalize(example.text), raw_input=example.text) is None, (
        f"{example.text!r} is listed as needing the model but a rule matches it"
    )


def test_every_example_names_a_real_action():
    for example in EXAMPLES:
        assert example.action in DISPATCHABLE, (
            f"{example.action} has no spec and could never run"
        )


def test_a_destructive_example_is_flagged_as_confirming():
    """The page draws a "Confirms" badge from the spec, not from a hand-kept
    list, so a spec that stopped confirming would show up here first."""
    rows = {row["text"]: row for row in catalogue()}
    delete = rows["delete the task call the bank"]
    assert delete["risk"] == "destructive"
    assert delete["confirms"] is True


def test_model_routed_examples_are_ones_the_model_may_actually_emit():
    """Suggesting a phrasing whose action the validator refuses from a model
    would be advertising a command that always fails."""
    for example in EXAMPLES:
        if example.by_rule:
            continue
        assert example.action in MODEL_ALLOWED, (
            f"{example.action.value} is not model-allowed, so {example.text!r} "
            "can never work the way the page says it does"
        )


def test_confirm_is_offered_only_as_a_spoken_answer():
    """CONFIRM is what authorises a deletion. It is deliberately not
    model-allowed, and the page must not imply otherwise."""
    confirm = [e for e in EXAMPLES if e.action is Action.CONFIRM]
    assert confirm, "the guide should explain how to approve a deletion"
    assert all(e.by_rule for e in confirm)
    assert not spec_for(Action.CONFIRM).model_allowed


# --- the filter control ------------------------------------------------------

def test_every_example_lands_in_a_filterable_category():
    shown = {row["value"] for row in categories()}
    for example in EXAMPLES:
        assert example.category in shown, (
            f"{example.category!r} has examples but no filter segment"
        )


def test_category_counts_add_up():
    rows = {row["value"]: row["count"] for row in categories()}
    assert rows["all"] == len(EXAMPLES)
    assert sum(v for k, v in rows.items() if k != "all") == len(EXAMPLES)


def test_the_filter_labels_are_short_enough_for_six_segments():
    """`SegmentedControl` divides its width evenly. Six full category names do
    not fit at the 1024px minimum window, and an overflowing control pushes the
    page wider than the window — the same failure the Flow test guards."""
    for row in categories():
        assert len(str(row["label"])) <= 10, f"{row['label']!r} will not fit a segment"


def test_every_category_has_at_least_one_example():
    counts = {name: 0 for name in Category.ORDER}
    for example in EXAMPLES:
        counts[example.category] += 1
    assert all(counts.values()), f"empty categories: {[k for k, v in counts.items() if not v]}"


# --- the page itself ---------------------------------------------------------

def test_the_page_runs_commands_through_the_ordinary_pipeline():
    """"Tap to test" must be the real thing.

    `Commands.submit` is the same entry point as the command bar, the palette
    and the microphone, so a destructive example still raises the shell's
    confirmation dialog. A page that called handlers or actions directly would
    be a second execution path, and the command architecture exists to have
    exactly one.
    """
    source = PAGE.read_text(encoding="utf-8")
    body = source[source.index("function test(text)"):source.index("function copy(text)")]

    assert "Commands.submit(" in body, "the test button does not use the command pipeline"
    assert "runAction(" not in body, "the test button bypasses the interpreter"


def test_the_page_does_not_keep_its_own_command_list():
    """The catalogue is Python data checked against the resolver above. A
    literal list in QML would be unverifiable by construction.

    Checked against everything *above* the Pro tips card: the tips quote a
    command or two as prose, which is the point of a tip, and a check blunt
    enough to forbid that would be forbidding the wrong thing. What must not
    exist is a second source for the list itself.
    """
    source = PAGE.read_text(encoding="utf-8")
    assert "Commands.catalogue()" in source
    assert "Commands.commandCategories()" in source

    listing = source[:source.index("// Pro tips")]
    for example in EXAMPLES:
        assert example.text not in listing, (
            f"{example.text!r} is hard-coded in the page as well as the catalogue"
        )


def test_the_page_uses_only_theme_tokens():
    """Same rule as every other page: a raw hex here means the token set is
    missing something, and the new page must not be the exception."""
    source = PAGE.read_text(encoding="utf-8")
    assert not re.findall(r'"#[0-9a-fA-F]{6}"', source)


def test_the_page_reuses_existing_components():
    """The brief for this page was that it must look like it always belonged.
    The mechanical part of that is: no new component definitions, and no
    QtQuick.Controls imported directly to reach for a stock widget."""
    source = PAGE.read_text(encoding="utf-8")

    assert source.lstrip().startswith("import QtQuick\nimport QtQuick.Layouts"), (
        "unexpected import block; the page should need no controls of its own"
    )
    assert "import QtQuick.Controls" not in source, (
        "a stock control here would not carry the design system's styling"
    )
    for component in ("PageScaffold", "Card", "StatCard", "Badge",
                      "SegmentedControl", "StcTextField", "StcButton", "EmptyState"):
        assert component in source, f"{component} is the established primitive for this"


# --- driving the real page ---------------------------------------------------

def test_the_page_loads_filters_and_runs_a_command(app_context, tmp_path, monkeypatch):
    """Loads CommandsPage.qml into a real QML engine and drives it.

    The static checks above prove the page *says* the right things. This one
    proves it works: the catalogue reaches the list, the search field filters
    it, and "Test" puts a real task in the real database through the real
    pipeline. Everything else on this page is presentation; these three are
    the page.
    """
    import time

    from PySide6.QtCore import QCoreApplication, QEventLoop, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression

    def read(page_object, name):
        """Read a QML property as plain Python.

        A property assigned from a Python slot comes back as a list; one
        computed by a QML expression comes back as a `QJSValue`. Both are
        normal, so the helper accepts either rather than the test caring.
        """
        value = page_object.property(name)
        return value.toVariant() if hasattr(value, "toVariant") else value

    def visible(page_object):
        return read(page_object, "visibleCommands")

    from stc.bridge.app_bridge import AppBridge
    from stc.bridge.command_bridge import CommandBridge
    from stc.bridge.navigation_bridge import NavigationBridge
    from stc.core.workers import WorkerPool
    from stc.runtime.monitor import ResourceMonitor
    from stc.runtime.policy import ResourcePolicy
    from stc.services.backup_service import BackupService
    from stc.services.intelligence_service import IntelligenceService
    from stc.services.voice_service import VoiceService

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    qt = QGuiApplication.instance() or QGuiApplication([])

    config = app_context.config
    workers = WorkerPool(io_workers=1)
    monitor = ResourceMonitor()
    policy = ResourcePolicy(monitor, config.resources, config.intelligence)

    from stc.intelligence.model_manager import ModelManager

    manager = ModelManager(
        config.intelligence, config.paths.models_dir, policy, app_context.events
    )
    commands = CommandBridge(app_context.router, workers)
    app_bridge = AppBridge(
        app_context.settings,
        IntelligenceService(manager, config.intelligence),
        VoiceService(config.voice, config.paths.models_dir, app_context.events),
        app_context.system, policy,
        BackupService(app_context.database, config.paths, app_context.activity),
        config.paths, workers, app_context.events,
    )

    engine = QQmlEngine()
    engine.addImportPath(str(UI))
    context = engine.rootContext()
    context.setContextProperty("Commands", commands)
    context.setContextProperty("App", app_bridge)
    context.setContextProperty("Nav", NavigationBridge())

    component = QQmlComponent(engine, QUrl.fromLocalFile(str(PAGE)))
    page = component.create(context)
    assert page is not None, [e.toString() for e in component.errors()]

    # The catalogue reached the page.
    assert len(read(page, "commands")) == len(EXAMPLES)
    assert len(visible(page)) == len(EXAMPLES)

    # Search narrows it, and to the right rows.
    page.setProperty("query", "chrome")
    matches = visible(page)
    assert 0 < len(matches) < len(EXAMPLES)
    assert all("chrome" in row["text"] for row in matches)

    # Category filtering narrows it too, and the two compose.
    page.setProperty("query", "")
    page.setProperty("filter", Category.NAVIGATION)
    assert all(row["category"] == Category.NAVIGATION for row in visible(page))

    # A search that matches nothing empties the list rather than failing.
    page.setProperty("query", "zzzzz no such command")
    assert visible(page) == []

    # "Test" runs the genuine pipeline, all the way to the database. Invoked
    # as the page's own function, so this exercises the button's actual code
    # path rather than a re-implementation of it.
    page.setProperty("query", "")
    page.setProperty("filter", "all")
    QQmlExpression(
        context, page, 'test("add task from the commands page tomorrow")'
    ).evaluate()

    assert page.property("testBusy") is True, "the page did not enter its loading state"

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        QCoreApplication.processEvents(QEventLoop.AllEvents, 10)
        time.sleep(0.01)
        if any(t.title == "from the commands page" for t in app_context.tasks.list()):
            break

    created = [t for t in app_context.tasks.list() if t.title == "from the commands page"]
    assert created, "the page's command path did not reach the database"

    # Copy is a bridge call, not a hidden TextEdit built to be selected.
    assert app_bridge.copyToClipboard("list my tasks") is True
    assert QGuiApplication.clipboard().text() == "list my tasks"
    assert app_bridge.copyToClipboard("") is False, "empty text should not touch the clipboard"

    page.deleteLater()
    workers.shutdown()
    del qt
