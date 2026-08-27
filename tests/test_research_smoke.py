"""A real headless search against the live web.

Skipped unless ``STC_RESEARCH_SMOKE=1``, because it opens Chromium and depends
on other people's servers being up and in a good mood — neither of which
belongs in a suite that has to pass on a machine with no network. Everything
else in the search tests runs against saved pages.

Run it with:

    STC_RESEARCH_SMOKE=1 python -m pytest tests/test_research_smoke.py -q -s

What it proves that the offline tests cannot: that Chromium actually launches
headless, that a real result page still parses, that a real page still
extracts, and — the part with teeth — that the browser process is gone
afterwards.
"""

from __future__ import annotations

import os
import time

import pytest

from stc.core.config import ResearchConfig
from stc.research.browser import BrowserOptions, HeadlessBrowser
from stc.research.models import SearchMode
from stc.research.security import is_safe_url
from stc.services.research_service import ResearchService

pytestmark = pytest.mark.skipif(
    os.environ.get("STC_RESEARCH_SMOKE") != "1",
    reason="live search smoke test; set STC_RESEARCH_SMOKE=1 to run",
)

QUERY = "windows 11 high cpu usage after update"


def test_the_headless_browser_launches_fetches_and_closes():
    browser = HeadlessBrowser(BrowserOptions(navigation_timeout_ms=20_000))
    started = time.monotonic()
    try:
        browser.start()
        startup = time.monotonic() - started
        assert browser.running
        print(f"\n  browser startup: {startup:.1f}s")

        result = browser.fetch("https://en.wikipedia.org/wiki/Global_interpreter_lock")
        print(f"  fetch: status={result.status} bytes={result.bytes} "
              f"{result.duration_ms}ms")
        assert result.ok and result.status == 200
        assert "interpreter" in result.html.lower()
    finally:
        browser.close()
    assert not browser.running


def test_the_browser_refuses_a_local_address_without_opening_it():
    browser = HeadlessBrowser()
    try:
        result = browser.fetch("http://127.0.0.1:9/secret")
        assert not result.ok and result.error == "unsafe url"
        assert not browser.running, "an unsafe URL should not even start the browser"
    finally:
        browser.close()


def test_a_real_web_search_returns_real_results_with_real_urls():
    service = ResearchService(ResearchConfig())
    try:
        started = time.monotonic()
        outcome = service.search(QUERY, SearchMode.WEB)
        elapsed = time.monotonic() - started

        print(f"\n  web search: {elapsed:.1f}s, {len(outcome.results)} results, "
              f"{outcome.stats['pagesFetched']} pages read, "
              f"{outcome.stats['extractedChars']} chars")
        for status in outcome.sources:
            print(f"    {status.name}: {status.state.value} ({status.results})")

        assert outcome.results, f"no results (sources: {[s.detail for s in outcome.sources]})"
        for result in outcome.results:
            assert is_safe_url(result.hit.url)
            assert result.hit.title and result.hit.domain and result.hit.source_name
        assert any(result.extracted for result in outcome.results), "no page was read"
        assert elapsed < ResearchConfig().web_budget_seconds + 15
    finally:
        service.shutdown()


def test_a_real_deep_search_reaches_the_five_sources_and_groups_what_it_finds():
    service = ResearchService(ResearchConfig())
    try:
        started = time.monotonic()
        outcome = service.search("windows 11 explorer high cpu usage", SearchMode.DEEP)
        elapsed = time.monotonic() - started

        print(f"\n  deep search: {elapsed:.1f}s, {len(outcome.results)} results, "
              f"{len(outcome.findings)} findings, "
              f"diversity {outcome.stats['diversity']}")
        for status in outcome.sources:
            print(f"    {status.name}: {status.state.value} ({status.results}) "
                  f"{status.detail[:60]}")

        reported = {status.source_id for status in outcome.sources}
        for expected in ("reddit", "stackoverflow", "github", "wikipedia", "superuser"):
            assert expected in reported, f"{expected} was never attempted"

        reached = [status for status in outcome.sources if status.ok]
        assert len(reached) >= 3, "fewer than three sources answered"
        assert outcome.results and outcome.findings

        for finding in outcome.findings:
            assert finding.statement
            for support in finding.supports:
                assert is_safe_url(support.hit.url)
    finally:
        service.shutdown()


def test_the_service_closes_its_browser_when_asked():
    service = ResearchService(ResearchConfig())
    try:
        service.search("global interpreter lock", SearchMode.WEB)
        assert service.status()["browserOpen"] is True
        assert service.release("test") is True
        assert service.status()["browserOpen"] is False
    finally:
        service.shutdown()
