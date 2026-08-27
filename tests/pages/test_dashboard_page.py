"""The Home page: the summary the user lands on."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import alive


def test_the_page_builds_and_is_the_one_resident(shell):
    page = shell.open("dashboard")
    assert alive(page)
    assert shell.nav.activePage() == "dashboard"


def test_it_is_the_start_page(shell):
    """Launch lands here, and nothing else is instantiated first."""
    assert shell.loader.property("residentPage") == "dashboard"
    assert shell.records("PAGE_UNLOAD") == []


def test_the_summary_counts_come_from_the_database(shell, data):
    data.tasks.create(title="one")
    data.tasks.create(title="two")
    data.projects.create(name="Website Refresh")

    summary = shell.data.summary
    assert summary["tasks"]["open"] == 2
    assert summary["projects"]["active"] == 1


def test_an_empty_install_summarises_as_zero_not_as_nothing(shell):
    summary = shell.data.summary
    assert summary["tasks"]["open"] == 0
    assert summary["projects"]["active"] == 0


def test_todays_tasks_are_todays_only(shell, data):
    today = date.today().isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    data.tasks.create(title="due today", due_on=today)
    data.tasks.create(title="due tomorrow", due_on=tomorrow)

    titles = [row["title"] for row in shell.data.todayTasks()]
    assert titles == ["due today"]


def test_upcoming_covers_the_window_and_stops_there(shell, data):
    data.tasks.create(title="soon", due_on=(date.today() + timedelta(days=3)).isoformat())
    data.tasks.create(title="later", due_on=(date.today() + timedelta(days=30)).isoformat())

    titles = [row["title"] for row in shell.data.upcomingTasks(7)]
    assert "soon" in titles and "later" not in titles


def test_leaving_the_page_releases_it(shell):
    first = shell.open("dashboard")
    shell.navigate("tasks")
    assert not alive(first), "the dashboard stayed in memory after leaving it"


def test_returning_rebuilds_rather_than_revives(shell):
    first = shell.open("dashboard")
    shell.navigate("notes")
    second = shell.navigate("dashboard")
    assert alive(second) and second is not first


def test_the_visit_is_measured_and_logged(shell):
    shell.navigate("tasks")
    shell.navigate("dashboard")
    loads = shell.records("PAGE_LOAD")
    assert any(record["page"] == "dashboard" for record in loads)
    for record in loads:
        for field in ("ramBeforeMb", "ramAfterMb", "durationMs"):
            assert field in record


def test_opening_it_loads_no_model(shell):
    shell.open("dashboard")
    assert shell.runtime.loads == 0 and shell.chat_runtime.loads == 0
