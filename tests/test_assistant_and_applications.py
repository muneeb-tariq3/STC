"""The Assistant and Applications pages, from the Python side.

The QML is exercised separately by driving the real engine; what is guarded
here is everything those two pages depend on and that a later change could
break without any test noticing:

* the deterministic-first split — a phrase the resolver knows must never reach
  the model, and a web search must never reach it at all;
* the route stamp the Assistant page shows;
* the `pid` entity, which exists so the Applications page can close one window
  out of three and which must remain unreachable from an interpreted command;
* the running/installed listings the page renders;
* both pages being registered everywhere a page has to be registered.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from stc.commands.intent import Intent
from stc.commands.validator import UI_ONLY_ENTITIES, IntentValidator
from stc.commands.vocabulary import Action, spec_for
from stc.core.errors import WindowsIntegrationError
from stc.core.result import ResultStatus
from stc.models.command import CommandSource
from stc.winint import processes
from stc.winint.processes import RunningProcess

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"


# =============================================================================
# Page registration
# =============================================================================

@pytest.mark.parametrize("page_id,source", [
    ("assistant", "AssistantPage.qml"),
    ("applications", "ApplicationsPage.qml"),
    ("commands", "CommandsPage.qml"),
])
def test_new_pages_are_registered_everywhere(page_id, source):
    """A page needs four registrations, and missing any one fails differently.

    Miss the navigation entry and nothing can reach it; miss the routing table
    and the shell loads a blank Loader; miss `qmldir` and the module import
    fails; miss the file and the whole thing is theatre.
    """
    from stc.bridge.navigation_bridge import PAGES
    from stc.commands.resolver import NAVIGATION_TARGETS

    assert page_id in PAGES, f"{page_id} missing from the navigation catalogue"
    assert (UI / "Stc" / "Pages" / source).exists()

    qmldir = (UI / "Stc" / "Pages" / "qmldir").read_text(encoding="utf-8")
    assert source in qmldir, f"{source} missing from Stc.Pages qmldir"

    main = (UI / "Main.qml").read_text(encoding="utf-8")
    assert f'"{page_id}"' in main and source in main, f"{page_id} missing from Main.qml routing"

    assert NAVIGATION_TARGETS[page_id] == page_id, "not reachable by a spoken 'go to' command"


def test_every_navigation_target_has_a_page():
    """A synonym pointing at a page that does not exist is a dead command."""
    from stc.bridge.navigation_bridge import PAGES
    from stc.commands.resolver import NAVIGATION_TARGETS

    unknown = {page for page in NAVIGATION_TARGETS.values() if page not in PAGES}
    assert not unknown, f"navigation targets with no page: {sorted(unknown)}"


def test_every_page_in_the_catalogue_has_a_qml_file():
    from stc.bridge.navigation_bridge import PAGES

    main = (UI / "Main.qml").read_text(encoding="utf-8")
    missing = [page for page in PAGES if f'"{page}"' not in main]
    assert not missing, f"pages absent from the routing table: {missing}"


def test_an_unrouted_page_falls_back_instead_of_rendering_nothing():
    """Python's catalogue and `Main.qml`'s routing table are two lists that
    have to agree, and when they don't the Loader is handed an empty source and
    draws *nothing* — no error, no log line, an empty page indistinguishable
    from a broken one.

    The static check above stops them drifting in the repository. This one
    covers the case it cannot: a *running* process older than the file on disk.
    The sidebar comes from Python and is rebuilt on restart, while `Main.qml`
    was read into the engine when the window opened — so editing the routing
    table while the app is open produces exactly this, and it is the single
    most confusing state the shell can be in.
    """
    main = (UI / "Main.qml").read_text(encoding="utf-8")
    loader = main[main.index("id: pageLoader"):main.index("// Command palette")]

    assert 'source: window.pageSources[Nav.currentPage] || ""' not in loader, (
        "an unknown page id must not resolve to an empty source"
    )
    assert "PlaceholderPage.qml" in loader, "no fallback page"
    assert "routed" in loader, "nothing distinguishes a routed page from a missing one"

    placeholder = (UI / "Stc" / "Pages" / "PlaceholderPage.qml").read_text(encoding="utf-8")
    assert "property string message" in placeholder, (
        "the fallback cannot explain itself, so it would claim the page is unbuilt"
    )


def test_a_button_that_can_fail_reports_its_failure():
    """`loadModel` ran on a worker, raised, and logged a traceback nobody
    looking at the button would ever find. On a machine short of memory the
    resource policy refuses every time, so "Load now" was a control that did
    nothing and said nothing — pressed ten times in ninety seconds by someone
    who had no way to know why.

    `toggleVoice` already had this treatment; `loadModel` did not.
    """
    import inspect

    from stc.bridge.app_bridge import AppBridge

    assert hasattr(AppBridge, "modelUnavailable"), "no way to report a refused load"

    source = inspect.getsource(AppBridge.loadModel)
    assert "modelUnavailable" in source, "loadModel still swallows its failure"
    assert "StcError" in source, "a refusal is ordinary and must be caught, not raised"
    # The message has to be bound before the deferred emit: Python clears an
    # `except ... as exc` name at the end of the block, so a lambda closing
    # over it raises NameError on the UI thread. This bit once already.
    assert "lambda: self.modelUnavailable.emit(message)" in source, (
        "bind the message to a local before posting it to the UI thread"
    )


# =============================================================================
# Assistant — routing
# =============================================================================

class _SpyIntelligence:
    """Stands in for the local model and records whether it was consulted."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def is_available(self) -> bool:
        return True

    def interpret(self, raw_text: str, normalized: str = "") -> Intent:
        self.calls.append(raw_text)
        return Intent(action=Action.UNKNOWN, source=CommandSource.MODEL,
                      raw_input=raw_text, normalized=normalized)


@pytest.fixture()
def watched(app_context):
    """The real router with the model replaced by a spy."""
    spy = _SpyIntelligence()
    app_context.router._intelligence = spy
    app_context.spy = spy
    return app_context


@pytest.mark.parametrize("text,action", [
    ("add task review the budget tomorrow", Action.CREATE_TASK),
    ("create project Website Refresh", Action.CREATE_PROJECT),
    # NAVIGATE deliberately outranks the list rules: someone who types
    # "show my tasks" wants the Tasks page, not a sentence counting them.
    ("show my tasks", Action.NAVIGATE),
    ("list my tasks", Action.LIST_TASKS),
    ("note that the rack is full", Action.CREATE_NOTE),
    ("search the web for qt quick", Action.WEB_SEARCH),
    ("go to applications", Action.NAVIGATE),
])
def test_the_assistant_panel_stays_off_the_model_for_known_phrasings(watched, text, action):
    """Every one of these is a rule match, so the model is never loaded.

    This is the whole justification for the deterministic layer: the common
    cases answer in microseconds instead of ten seconds.
    """
    explained = watched.router.explain(text)
    assert explained["deterministic"] == action.value, explained
    assert explained["wouldEscalate"] is False

    watched.router.handle_text(text)
    assert watched.spy.calls == [], f"{text!r} reached the model"


def test_an_unmatched_phrase_does_escalate(watched):
    watched.router.handle_text(
        "I need to remember to renew the office insurance before the end of next week"
    )
    assert len(watched.spy.calls) == 1


def test_a_web_search_never_reaches_the_model(watched):
    """A search term is not an instruction, so it is not interpreted.

    The page issues WEB_SEARCH directly rather than submitting the text, which
    also means a query that happens to read like a command — "delete the
    budget task" — is searched for, not obeyed.
    """
    watched.router.handle_intent(
        Intent.from_ui(Action.WEB_SEARCH, query="delete the budget task")
    )
    assert watched.spy.calls == []
    assert watched.tasks.list(include_closed=True) == []


# =============================================================================
# Assistant — the route stamp
# =============================================================================

def test_a_result_says_which_route_produced_it(app_context):
    ok = app_context.router.handle_text("add task water the plants")
    assert ok.data["source"] == "deterministic"

    from_ui = app_context.router.handle_intent(
        Intent.from_ui(Action.CREATE_TASK, title="from a button")
    )
    assert from_ui.data["source"] == "ui"


def test_a_refusal_and_a_question_both_carry_the_route(app_context):
    """Not only the happy path: the page badges every outcome."""
    rejected = app_context.router.handle_text("asdfgh qwerty zxcvb")
    assert rejected.status is ResultStatus.REJECTED
    assert rejected.data["source"] == "deterministic"

    asked = app_context.router.handle_text("add a task")
    assert asked.status is ResultStatus.NEEDS_INPUT
    assert asked.data["source"] == "deterministic"


# =============================================================================
# Assistant — incomplete input
# =============================================================================

@pytest.mark.parametrize("text,missing", [
    ("add a task", "title"),
    ("create task", "title"),
    ("new todo", "title"),
    ("create a project", "name"),
    ("start new project", "name"),
])
def test_a_bare_create_asks_for_what_is_missing(app_context, text, missing):
    """"add a task" is understood and one answer short — not gibberish.

    Before these rules existed the phrase fell through to UNKNOWN and came
    back as "I didn't catch a command in that", which is simply untrue.
    """
    result = app_context.router.handle_text(text)
    assert result.status is ResultStatus.NEEDS_INPUT, result.message
    assert result.missing == [missing]
    assert result.message.endswith("?"), result.message


def test_a_named_create_still_wins_over_the_bare_rule(app_context):
    """Rule order: the bare form must not shadow the useful one."""
    result = app_context.router.handle_text("add a task to call the supplier")
    assert result.ok
    assert any(t.title == "call the supplier"
               for t in app_context.tasks.list(include_closed=True))


# =============================================================================
# Web search — the characters people actually type
# =============================================================================

@pytest.fixture()
def searches(app_context, monkeypatch):
    """Capture what reaches the browser."""
    from stc.winint import launcher

    captured: list[str] = []
    monkeypatch.setattr(
        launcher, "open_url", lambda url: captured.append(url)
    )
    return captured


@pytest.mark.parametrize("query", [
    "cats & dogs",
    "a < b > c",
    "c++ <algorithm>",
    "what is $PATH",
    "shell | pipe",
    "back`tick`",
    "semi;colon",
    'quoted "phrase" 100%',
    "#hashtag",
])
def test_ordinary_punctuation_in_a_search_is_allowed(app_context, searches, query):
    """These were all refused once, for a threat the encoding step removes.

    `quote_plus` turns every one of these characters into a percent-escape
    before it becomes part of a URL, and the term is never interpolated into
    anything else. Rejecting them only ever broke real English.
    """
    result = app_context.router.handle_intent(
        Intent.from_ui(Action.WEB_SEARCH, query=query)
    )
    assert result.ok, result.message
    assert len(searches) == 1

    url = searches[0]
    for character in " <>\"`|;":
        assert character not in url, f"{character!r} reached the URL unencoded: {url}"


@pytest.mark.parametrize("query", ["line\nbreak", "bell\x07here", "esc\x1bhere"])
def test_control_characters_in_a_search_are_still_refused(app_context, searches, query):
    result = app_context.router.handle_intent(
        Intent.from_ui(Action.WEB_SEARCH, query=query)
    )
    assert result.status is ResultStatus.REJECTED
    assert searches == []


def test_a_null_byte_is_stripped_before_it_can_be_judged(app_context, searches):
    """NUL is removed by the text coercion every entity goes through, so the
    control-character screen never sees one. Recorded because the obvious
    reading of that screen — "a NUL is rejected" — is wrong."""
    result = app_context.router.handle_intent(
        Intent.from_ui(Action.WEB_SEARCH, query="null\x00byte")
    )
    assert result.ok
    assert searches == ["https://duckduckgo.com/?q=nullbyte"]


def test_an_empty_search_asks_rather_than_opening_a_blank_page(app_context, searches):
    result = app_context.router.handle_intent(Intent.from_ui(Action.WEB_SEARCH, query="  "))
    assert result.status is ResultStatus.NEEDS_INPUT
    assert result.missing == ["query"]
    assert searches == []


def test_a_browser_that_refuses_produces_a_failure_not_a_silence(app_context, monkeypatch):
    """The page's error state has to be reachable, or it is decoration."""
    import webbrowser

    monkeypatch.setattr(webbrowser, "open", lambda url, new=0, autoraise=True: False)
    result = app_context.router.handle_intent(
        Intent.from_ui(Action.WEB_SEARCH, query="anything")
    )
    assert result.status is ResultStatus.FAILED
    assert "browser" in result.message.lower()


def test_the_search_engine_choice_reaches_the_url(app_context, searches):
    app_context.router.handle_intent(
        Intent.from_ui(Action.WEB_SEARCH, query="pyside6", engine="google")
    )
    assert searches[0].startswith("https://www.google.com/search?q=")


# =============================================================================
# Applications — the pid entity
# =============================================================================

def test_pid_is_declared_but_ui_only():
    assert "pid" in spec_for(Action.CLOSE_APPLICATION).optional
    assert "pid" in UI_ONLY_ENTITIES


@pytest.mark.parametrize("source", [CommandSource.MODEL, CommandSource.DETERMINISTIC])
def test_only_the_ui_may_name_a_process_id(source):
    """A pid is a machine fact off a list, not something a sentence can mean.

    If the model could emit one it would be guessing a number, and the number
    would name somebody's unsaved work.
    """
    intent = Intent(
        action=Action.CLOSE_APPLICATION,
        entities={"target": "chrome", "pid": 4242},
        source=source,
        confidence=1.0,
    )
    validated = IntentValidator().validate(intent)
    assert "pid" not in validated.entities
    assert validated.entities["target"] == "chrome"


def test_the_ui_may_name_a_process_id():
    intent = Intent.from_ui(Action.CLOSE_APPLICATION, target="Chrome", pid=4242)
    validated = IntentValidator().validate(intent)
    assert validated.entities["pid"] == 4242


@pytest.mark.parametrize("value", ["not a number", -1, 0, True, None, ""])
def test_a_malformed_process_id_is_dropped_not_guessed(value):
    intent = Intent.from_ui(Action.CLOSE_APPLICATION, target="Chrome", pid=value)
    validated = IntentValidator().validate(intent)
    assert "pid" not in validated.entities, "a bad pid must fall back to matching by name"


# =============================================================================
# Applications — closing
# =============================================================================

@pytest.fixture()
def fake_windows(monkeypatch):
    """A fixed set of windowed processes, and a record of what was closed."""
    live = [
        RunningProcess(pid=101, name="chrome.exe", window_title="Inbox - Chrome"),
        RunningProcess(pid=102, name="chrome.exe", window_title="Docs - Chrome"),
        RunningProcess(pid=103, name="code.exe", window_title="stc - Visual Studio Code"),
        RunningProcess(pid=4, name="explorer.exe", window_title="File Explorer"),
    ]
    closed: list[RunningProcess] = []
    monkeypatch.setattr(processes, "list_processes_with_windows", lambda: live)
    monkeypatch.setattr(
        processes, "close_process",
        lambda process: closed.append(process) or True,
    )
    return live, closed


def test_a_pid_closes_exactly_that_window(app_context, fake_windows):
    """The reason `pid` exists: "close Chrome" cannot choose between two."""
    _, closed = fake_windows

    ambiguous = app_context.router.handle_intent(
        Intent.from_ui(Action.CLOSE_APPLICATION, target="chrome")
    )
    assert ambiguous.status is ResultStatus.FAILED
    assert "Several windows" in ambiguous.message
    assert closed == []

    exact = app_context.router.handle_intent(
        Intent.from_ui(Action.CLOSE_APPLICATION, target="Chrome", pid=102)
    )
    assert exact.ok, exact.message
    assert [p.pid for p in closed] == [102]


def test_a_stale_pid_closes_nothing(app_context, fake_windows):
    """The pid the page captured may have exited, and the number may have been
    reused. Re-enumerating is the only safe answer."""
    _, closed = fake_windows

    result = app_context.router.handle_intent(
        Intent.from_ui(Action.CLOSE_APPLICATION, target="Ghost", pid=999999)
    )
    assert result.status is ResultStatus.FAILED
    assert "running" in result.message.lower()
    assert closed == []


def test_closing_something_that_is_not_running_is_refused(app_context, fake_windows):
    _, closed = fake_windows
    result = app_context.router.handle_intent(
        Intent.from_ui(Action.CLOSE_APPLICATION, target="Photoshop")
    )
    assert result.status is ResultStatus.FAILED
    assert closed == []


def test_a_windows_owned_process_is_never_closed(app_context, monkeypatch):
    """`explorer.exe` is in the protected set, pid or no pid."""
    live = [RunningProcess(pid=4, name="explorer.exe", window_title="File Explorer")]
    monkeypatch.setattr(processes, "list_processes_with_windows", lambda: live)

    result = app_context.router.handle_intent(
        Intent.from_ui(Action.CLOSE_APPLICATION, target="explorer", pid=4)
    )
    assert result.status is ResultStatus.FAILED
    assert "Windows" in result.message


def test_closing_can_be_switched_off(app_context, fake_windows):
    _, closed = fake_windows
    app_context.settings.set("system.allow_app_close", False)
    try:
        result = app_context.router.handle_intent(
            Intent.from_ui(Action.CLOSE_APPLICATION, target="Chrome", pid=101)
        )
        assert result.status is ResultStatus.FAILED
        assert "turned off" in result.message
        assert closed == []
    finally:
        app_context.settings.set("system.allow_app_close", True)


# =============================================================================
# Applications — opening
# =============================================================================

def test_opening_an_unknown_application_is_refused_by_name(app_context):
    """No filesystem probing, no guessing: the index either knows it or not."""
    with pytest.raises(WindowsIntegrationError) as raised:
        app_context.system.open_application("Definitely Not Installed 12345")
    assert "Definitely Not Installed 12345" in raised.value.user_message


def test_launching_can_be_switched_off(app_context):
    app_context.settings.set("system.allow_app_launch", False)
    try:
        with pytest.raises(WindowsIntegrationError) as raised:
            app_context.system.open_application("anything")
        assert "turned off" in raised.value.user_message
    finally:
        app_context.settings.set("system.allow_app_launch", True)


# =============================================================================
# Applications — the listings the page renders
# =============================================================================

def test_the_installed_listing_carries_a_running_flag(app_context, monkeypatch, tmp_path):
    """The badge and the Close button must agree, so both use one predicate."""
    from stc.winint.app_index import IndexedApp

    indexed = [
        IndexedApp(name="Google Chrome", target=str(tmp_path / "chrome.lnk")),
        IndexedApp(name="Photoshop", target=str(tmp_path / "ps.lnk")),
    ]
    monkeypatch.setattr(app_context.system._index, "search", lambda q, limit=200: indexed)
    monkeypatch.setattr(app_context.system._index, "all", lambda: indexed)
    monkeypatch.setattr(
        processes, "list_processes_with_windows",
        lambda: [RunningProcess(pid=101, name="chrome.exe",
                                window_title="Inbox - Google Chrome")],
    )

    rows = app_context.system.list_applications()
    by_name = {row["name"]: row for row in rows}
    assert by_name["Google Chrome"]["running"] is True
    assert by_name["Photoshop"]["running"] is False
    assert all(row["target"] for row in rows)


def test_the_running_listing_is_shaped_for_the_page(app_context, monkeypatch):
    monkeypatch.setattr(
        processes, "list_processes_with_windows",
        lambda: [
            RunningProcess(pid=9, name="zed.exe", window_title="Zed"),
            RunningProcess(pid=4, name="explorer.exe", window_title="Alpha"),
        ],
    )

    rows = app_context.system.list_running_applications()
    assert [row["title"] for row in rows] == ["Alpha", "Zed"], "must be stably sorted"
    assert all(isinstance(row["pid"], int) and row["pid"] > 0 for row in rows)
    assert {row["title"]: row["systemOwned"] for row in rows} == {"Alpha": True, "Zed": False}
    # "protected" is a reserved word in JavaScript; the key must never be named
    # after it or the QML side becomes a parse hazard.
    assert all("protected" not in row for row in rows)


def test_the_window_list_is_enumerated_once_per_listing(app_context, monkeypatch, tmp_path):
    """One EnumWindows pass for the whole page, not one per application."""
    from stc.winint.app_index import IndexedApp

    calls = []
    monkeypatch.setattr(
        app_context.system._index, "all",
        lambda: [IndexedApp(name=f"App {i}", target=str(tmp_path / f"{i}.lnk"))
                 for i in range(40)],
    )
    monkeypatch.setattr(
        processes, "list_processes_with_windows",
        lambda: calls.append(1) or [],
    )

    app_context.system.list_applications()
    assert len(calls) == 1, f"enumerated the desktop {len(calls)} times for one listing"


def test_find_by_name_and_the_running_badge_use_the_same_predicate():
    live = [RunningProcess(pid=1, name="code.exe", window_title="stc - Visual Studio Code")]
    assert processes.matches_name("code", live[0]) is True
    assert processes.find_by_name("code", live) == live
    assert processes.matches_name("photoshop", live[0]) is False
    assert processes.find_by_name("photoshop", live) == []


def test_find_by_name_reuses_a_supplied_window_list(monkeypatch):
    monkeypatch.setattr(
        processes, "list_processes_with_windows",
        lambda: pytest.fail("should not enumerate when a list was supplied"),
    )
    assert processes.find_by_name("anything", []) == []


# =============================================================================
# The QML both pages rely on
# =============================================================================

@pytest.mark.parametrize("page,permitted", [
    ("AssistantPage.qml", {"WEB_SEARCH"}),
    ("ApplicationsPage.qml", {"OPEN_APPLICATION", "CLOSE_APPLICATION"}),
    # The commands guide issues *nothing* directly. Its "Test" button submits
    # the example's text to the ordinary interpreter, which is the whole point:
    # a page that demonstrates commands by calling actions behind the
    # interpreter's back would be demonstrating something else.
    ("CommandsPage.qml", set()),
])
def test_a_page_can_only_issue_the_actions_it_is_for(page, permitted):
    """Both pages sit next to the Windows layer, which is exactly where a
    "run this for me" affordance would look natural and be catastrophic.

    The vocabulary is closed, so nothing outside `Action` could run anyway —
    but a page quietly gaining OPEN_FILE or CHANGE_SETTING is a scope change
    that should have to be argued for, not slipped in.
    """
    source = (UI / "Stc" / "Pages" / page).read_text(encoding="utf-8")
    issued = set(re.findall(r'runAction\(\s*"([A-Z_]+)"', source))
    assert issued == permitted, f"{page} issues {sorted(issued)}"


def test_a_flow_inside_a_layout_states_a_preferred_width():
    """A `Flow` reports its *unwrapped* total as `implicitWidth`.

    Put one in a ColumnLayout without saying otherwise and the layout adopts
    that as the width it wants, so instead of wrapping, the flow pushes the
    whole page wider than the window — the content column overflows and the
    page's own buttons go off screen. `Layout.preferredWidth: 0` hands the
    decision back to `fillWidth`, which is what wrapping needs.

    Same family as the `on*` property trap: silent, visual, and only ever
    noticed at the minimum window size.
    """
    flow = re.compile(r"\bFlow\s*\{(.*?)\n(\s*)\}", re.S)
    violations = []
    for path in UI.rglob("*.qml"):
        source = path.read_text(encoding="utf-8")
        for match in flow.finditer(source):
            body = match.group(1)
            if "Layout." not in body:
                continue        # not in a layout; sizes itself
            if "Layout.preferredWidth" not in body:
                violations.append(path.name)
    assert not violations, (
        f"Flow in a layout without Layout.preferredWidth: {sorted(set(violations))}"
    )


def test_the_new_pages_hardcode_no_colours():
    """Components are checked by the architecture suite; pages are not, and
    these two carry status tints that are easy to write as raw hex."""
    hex_colour = re.compile(r'"#[0-9a-fA-F]{6}"')
    for name in ("AssistantPage.qml", "ApplicationsPage.qml", "CommandsPage.qml"):
        source = (UI / "Stc" / "Pages" / name).read_text(encoding="utf-8")
        assert not hex_colour.findall(source), f"{name} hard-codes a colour"


def test_the_web_panel_issues_web_search_directly():
    """Submitting the raw text instead would let a query be interpreted as a
    command. The page must call the action, not the interpreter."""
    source = (UI / "Stc" / "Pages" / "AssistantPage.qml").read_text(encoding="utf-8")
    search_body = source[source.index("function searchWeb()"):source.index("function clearWeb()")]
    assert 'runAction("WEB_SEARCH"' in search_body
    assert "Commands.submit(" not in search_body
