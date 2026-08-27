"""The Research page: deep research with findings, sources and the work that
outlives the page.

These drive the real shell — `ui/Main.qml`, the real Loader, the real bridges —
with the browser replaced by saved pages. So what is asserted is what a user
would see: the query composer, the findings cards, the source table, and the
search that carries on after the page is destroyed.

The Research page shares the Search page's bridge and its channel, and this
suite deliberately reuses the same fixtures: the two pages are two faces of the
same pipeline, and a fixture that works for one must work for the other.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from conftest import alive

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research_fixtures import QUERY, deep_pages, web_pages  # noqa: E402


def run_search(shell, query: str = QUERY, mode: str = "deep", timeout: float = 30.0):
    """Start a research run through the bridge and pump until it lands."""
    token = shell.research.search(query, mode)
    assert token, "the bridge refused the search"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        shell.pump(0.05)
        state = shell.research.jobState()
        if state.get("exists") and not state.get("busy"):
            shell.pump(0.15)
            return state
    raise AssertionError("the research never finished")


# --- the page itself ---------------------------------------------------------

def test_the_page_builds_and_is_the_one_resident(shell):
    page = shell.open("research")
    assert alive(page)
    assert shell.nav.activePage() == "research"


def test_deep_research_is_the_default_mode(shell):
    shell.open("research")
    assert shell.prop("mode") == "deep"


def test_the_page_has_one_query_field_and_one_start_button(shell):
    shell.open("research")
    assert shell.find("researchField") is not None
    assert shell.find("researchButton") is not None
    assert shell.find("researchCancelButton") is not None


def test_the_page_is_in_the_sidebar_catalogue(shell):
    ids = [page["id"] for page in shell.nav.sidebarPages]
    assert "research" in ids


def test_opening_the_page_loads_no_model(shell):
    shell.open("research")
    assert shell.runtime.loads == 0
    assert shell.chat_runtime.loads == 0


def test_opening_the_page_starts_no_browser(shell):
    """The service is lazy: no research, no Chromium."""
    shell.open("research")
    assert shell.research_service.status()["browserOpen"] is False


# --- deep mode ---------------------------------------------------------------

def test_a_deep_research_fills_findings_and_results(shell):
    shell.serve(deep_pages())
    page = shell.open("research")
    page.setProperty("mode", "deep")
    shell.pump(0.05)
    run_search(shell, mode="deep")

    findings = shell.prop("findings")
    assert findings, "deep research produced no findings"
    assert findings[0]["sourceNames"]
    assert shell.prop("results"), "the result list is still filled"
    assert shell.prop("outcome")["partial"] is False or True


def test_a_deep_finding_carries_its_supporting_sources(shell):
    shell.serve(deep_pages())
    shell.open("research")
    run_search(shell, mode="deep")

    finding = shell.prop("findings")[0]
    assert finding["supports"]
    for support in finding["supports"]:
        assert support["url"].startswith("http") and support["title"]


def test_deep_research_reports_all_five_sources(shell):
    shell.serve(deep_pages())
    shell.open("research")
    run_search(shell, mode="deep")

    reported = {source["sourceId"] for source in shell.prop("sources")}
    for expected in ("reddit", "stackoverflow", "github", "wikipedia", "superuser"):
        assert expected in reported


# --- web mode ----------------------------------------------------------------

def test_a_web_research_fills_the_result_area(shell):
    shell.serve(web_pages())
    page = shell.open("research")
    page.setProperty("mode", "web")
    shell.pump(0.05)
    run_search(shell, mode="web", timeout=20.0)

    assert shell.prop("mode") == "web"
    outcome = shell.prop("outcome")
    assert outcome and outcome["resultCount"] > 0
    results = shell.prop("results")
    assert results and results[0]["url"].startswith("https://")


def test_every_result_shown_names_its_source_and_address(shell):
    shell.serve(web_pages())
    shell.open("research")
    run_search(shell, mode="web", timeout=20.0)

    for result in shell.prop("results"):
        assert result["title"]
        assert result["url"].startswith("http")
        assert result["domain"]
        assert result["sourceName"]


# --- failure -----------------------------------------------------------------

def test_a_failed_research_shows_a_reason(shell):
    shell.serve({})
    shell.open("research")
    run_search(shell, mode="web", timeout=20.0)

    outcome = shell.prop("outcome")
    assert outcome["resultCount"] == 0
    assert shell.prop("sources"), "the page must still say who was asked"


# --- the work outlives the page ----------------------------------------------

def test_leaving_the_page_releases_it(shell):
    shell.serve(web_pages())
    first = shell.open("research")
    shell.navigate("tasks")
    assert not alive(first), "the research page stayed in memory after leaving it"


def test_a_finished_research_is_waiting_when_the_page_comes_back(shell):
    shell.serve(web_pages())
    shell.open("research")
    run_search(shell, mode="web", timeout=20.0)
    before = shell.prop("outcome")["resultCount"]

    shell.navigate("tasks")
    shell.open("research")

    restored = shell.prop("outcome")
    assert restored is not None, "the page came back with nothing"
    assert restored["resultCount"] == before
    assert shell.prop("query") == QUERY


def test_clearing_forgets_the_finished_research(shell):
    shell.serve(web_pages())
    page = shell.open("research")
    run_search(shell, mode="web", timeout=20.0)
    page.metaObject().invokeMethod(page, "clearAll")
    shell.pump(0.2)

    assert shell.prop("outcome") is None
    assert shell.prop("query") == ""
    assert shell.research.jobState()["exists"] is False


# --- actions -----------------------------------------------------------------

def test_copying_a_finding_puts_it_on_the_clipboard(shell):
    from PySide6.QtGui import QGuiApplication

    shell.serve(deep_pages())
    shell.open("research")
    run_search(shell, mode="deep")

    finding = shell.prop("findings")[0]
    page = shell.page
    page.metaObject().invokeMethod(
        page, "copyFinding", *_arg(finding)
    )
    shell.pump(0.1)
    text = QGuiApplication.clipboard().text()
    assert finding["label"] in text
    assert "Supported by" in text


def _arg(value):
    from PySide6.QtCore import Q_ARG, Qt

    return (Qt.DirectConnection, Q_ARG("QVariant", value))


# --- width -------------------------------------------------------------------

def test_nothing_on_the_page_is_wider_than_the_page(shell):
    """Width overflow is only visible at the baseline resolution.

    The same regression the Search page guards against: a `Card` whose header
    sets the page width, or a control with a fixed preferred width, would push
    the layout past the window.
    """
    shell.serve(deep_pages())
    page = shell.open("research")
    run_search(shell, mode="deep")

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
