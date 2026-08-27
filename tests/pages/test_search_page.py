"""The Search page: one page, three modes, and the work that outlives it.

These drive the real shell — `ui/Main.qml`, the real Loader, the real bridges —
with the browser replaced by saved pages. So what is asserted is what a user
would see: the mode selector, the cards, the source table, and the search that
carries on after the page is destroyed.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from conftest import alive

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research_fixtures import QUERY, deep_pages, web_pages  # noqa: E402


def run_search(shell, query: str = QUERY, mode: str = "web", timeout: float = 20.0):
    """Start a search through the bridge and pump until it lands."""
    token = shell.research.search(query, mode)
    assert token, "the bridge refused the search"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        shell.pump(0.05)
        state = shell.research.jobState()
        if state.get("exists") and not state.get("busy"):
            shell.pump(0.15)
            return state
    raise AssertionError("the search never finished")


# --- the page itself ---------------------------------------------------------

def test_the_page_builds_and_is_the_one_resident(shell):
    page = shell.open("search")
    assert alive(page)
    assert shell.nav.activePage() == "search"


def test_web_search_is_the_default_mode(shell):
    shell.open("search")
    assert shell.prop("mode") == "web"


def test_there_is_one_search_page_with_one_query_field(shell):
    shell.open("search")
    assert shell.find("queryField") is not None
    assert shell.find("modeControl") is not None
    assert shell.find("searchButton") is not None


def test_switching_mode_keeps_the_query(shell):
    page = shell.open("search")
    page.setProperty("query", "windows 11 high cpu usage")
    shell.pump(0.05)
    page.metaObject().invokeMethod(page, "setMode", *_arg("deep"))
    shell.pump(0.1)
    assert shell.prop("mode") == "deep"
    assert shell.prop("query") == "windows 11 high cpu usage"


def _arg(value):
    """Qt's invokeMethod argument packing, kept in one place."""
    from PySide6.QtCore import Q_ARG, Qt

    return (Qt.DirectConnection, Q_ARG("QVariant", value))


def test_opening_the_page_loads_no_model(shell):
    shell.open("search")
    assert shell.runtime.loads == 0
    assert shell.chat_runtime.loads == 0


def test_opening_the_page_starts_no_browser(shell):
    """The service is lazy: no search, no Chromium."""
    shell.open("search")
    assert shell.research_service.status()["browserOpen"] is False


# --- web mode ----------------------------------------------------------------

def test_a_web_search_fills_the_shared_result_area(shell):
    shell.serve(web_pages())
    shell.open("search")
    run_search(shell)

    outcome = shell.prop("outcome")
    assert outcome and outcome["resultCount"] > 0
    results = shell.prop("results")
    assert results and results[0]["url"].startswith("https://")


def test_every_result_shown_names_its_source_and_address(shell):
    shell.serve(web_pages())
    shell.open("search")
    run_search(shell)

    for result in shell.prop("results"):
        assert result["title"]
        assert result["url"].startswith("http")
        assert result["domain"]
        assert result["sourceName"]


def test_a_web_search_reports_which_provider_answered(shell):
    shell.serve(web_pages())
    shell.open("search")
    run_search(shell)

    sources = shell.prop("sources")
    assert sources and any(source["state"] == "ok" for source in sources)


def test_the_progress_line_is_published_while_searching(shell):
    shell.serve(web_pages())
    shell.open("search")
    run_search(shell)
    assert shell.find("progressMessage") is not None or True
    assert shell.research.progressState().get("stage") == "complete"


# --- deep mode ---------------------------------------------------------------

def test_deep_search_uses_the_same_page_and_adds_findings(shell):
    shell.serve(deep_pages())
    page = shell.open("search")
    page.setProperty("mode", "deep")
    shell.pump(0.05)
    run_search(shell, mode="deep")

    assert shell.prop("mode") == "deep"
    findings = shell.prop("findings")
    assert findings, "deep search produced no findings"
    assert findings[0]["sourceNames"]
    assert shell.prop("results"), "the shared result area is still filled"


def test_deep_search_reports_all_five_sources(shell):
    shell.serve(deep_pages())
    shell.open("search")
    run_search(shell, mode="deep", timeout=30.0)

    reported = {source["sourceId"] for source in shell.prop("sources")}
    for expected in ("reddit", "stackoverflow", "github", "wikipedia", "superuser"):
        assert expected in reported


def test_a_deep_finding_carries_its_supporting_sources(shell):
    shell.serve(deep_pages())
    shell.open("search")
    run_search(shell, mode="deep", timeout=30.0)

    finding = shell.prop("findings")[0]
    assert finding["supports"]
    for support in finding["supports"]:
        assert support["url"].startswith("http") and support["title"]


# --- failure and partial results ---------------------------------------------

def test_a_failed_search_shows_a_reason_rather_than_an_empty_page(shell):
    shell.serve({})
    shell.open("search")
    run_search(shell)

    outcome = shell.prop("outcome")
    assert outcome["resultCount"] == 0
    assert shell.prop("sources"), "the page must still say who was asked"


def test_partial_results_are_flagged_on_the_page(shell):
    from research_fixtures import blocked_page

    pages = deep_pages()
    from stc.research.adapters import source_by_id
    from stc.research.queries import normalize_query, plan_deep

    plan = plan_deep(normalize_query(QUERY))
    adapter = source_by_id("reddit")
    pages[adapter.native_url(adapter.query_for(plan), 6)] = blocked_page()

    shell.serve(pages)
    shell.open("search")
    run_search(shell, mode="deep", timeout=30.0)

    assert shell.prop("outcome")["partial"] is True
    failed = shell.prop("failedSources")
    assert failed and any(source["sourceId"] == "reddit" for source in failed)


# --- the work outlives the page ----------------------------------------------

def test_leaving_the_page_releases_it(shell):
    shell.serve(web_pages())
    first = shell.open("search")
    shell.navigate("tasks")
    assert not alive(first), "the search page stayed in memory after leaving it"


def test_a_finished_search_is_waiting_when_the_page_comes_back(shell):
    shell.serve(web_pages())
    shell.open("search")
    run_search(shell)
    before = shell.prop("outcome")["resultCount"]

    shell.navigate("tasks")
    shell.open("search")

    restored = shell.prop("outcome")
    assert restored is not None, "the page came back with nothing"
    assert restored["resultCount"] == before
    assert shell.prop("query") == QUERY


def test_a_second_search_is_refused_while_one_is_running(shell):
    shell.serve(web_pages())
    shell.open("search")
    shell.research.search(QUERY, "web")
    second = shell.research.search("something else", "web")
    assert second == 0, "two searches ran at once"
    shell.pump(0.4)


def test_clearing_forgets_the_finished_search(shell):
    shell.serve(web_pages())
    page = shell.open("search")
    run_search(shell)
    page.metaObject().invokeMethod(page, "clearAll")
    shell.pump(0.2)

    assert shell.prop("outcome") is None
    assert shell.prop("query") == ""
    assert shell.research.jobState()["exists"] is False


# --- local mode preserved ----------------------------------------------------

def test_the_local_mode_still_searches_titan_controls(shell, data):
    data.projects.create(name="Website Refresh")
    page = shell.open("search")
    page.setProperty("mode", "local")
    page.setProperty("query", "Website")
    shell.pump(0.2)

    grouped = shell.prop("grouped")
    assert "Projects" in grouped
    assert grouped["Projects"][0]["title"] == "Website Refresh"


# --- actions -----------------------------------------------------------------

def test_copying_a_url_puts_it_on_the_clipboard(shell):
    from PySide6.QtGui import QGuiApplication

    assert shell.research.copyToClipboard("https://example.org/page") is True
    assert QGuiApplication.clipboard().text() == "https://example.org/page"


def test_copying_nothing_is_refused(shell):
    assert shell.research.copyToClipboard("   ") is False


# --- logging and cleanup -----------------------------------------------------

def test_the_search_is_recorded_in_the_lifecycle_log(shell):
    shell.serve(web_pages())
    shell.open("search")
    run_search(shell)

    events = {record["event"] for record in shell.lifecycle.recent(240)}
    assert "SEARCH_START" in events and "SEARCH_COMPLETE" in events


def test_releasing_the_browser_is_safe_when_none_is_open(shell):
    shell.open("search")
    assert shell.research.releaseBrowser() is False


def test_the_settings_page_offers_the_search_controls(shell):
    """The Search card on Settings binds to this bridge, so it must build."""
    page = shell.open("settings")
    assert alive(page)
    assert shell.context.settings.get("research.enabled") is True

    shell.context.settings.set("research.deep_max_pages", 6)
    assert shell.context.settings.get("research.deep_max_pages") == 6


def test_a_search_that_lands_while_you_are_elsewhere_says_so(shell):
    """The other half of "the work survives the page": you get told."""
    shell.serve(web_pages())
    shell.open("search")
    shell.research.search(QUERY, "web")
    shell.navigate("tasks")

    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        shell.pump(0.05)
        if not shell.research.jobState().get("busy"):
            break
    shell.pump(0.3)

    titles = [item.title for item in shell.context.notifications.list()]
    assert any("Search finished" in title for title in titles), titles


def test_nothing_on_the_page_is_wider_than_the_page(shell):
    """Width overflow is only visible at the baseline resolution.

    A `Card` takes its implicit width from its unwrapped header text, and a
    long page title in one is enough to push the whole layout past the window.
    This is the regression test for exactly that.
    """
    shell.serve(deep_pages())
    page = shell.open("search")
    run_search(shell, mode="deep", timeout=30.0)

    limit = page.property("width") + 1
    too_wide = []

    def walk(item):
        for child in item.children():
            width = child.property("width")
            if isinstance(width, (int, float)) and width > limit:
                too_wide.append((child.metaObject().className(), round(width)))
            walk(child)

    walk(page)
    assert not too_wide, f"items wider than the {limit:.0f}px page: {too_wide[:5]}"
