"""Deep Search: five sources, grouped findings, and honest failure.

The rule these tests exist to hold: **Deep Search may never report a source it
did not reach.** Each adapter is exercised alone against its own saved payload,
then together, then with sources removed one at a time — because the interesting
behaviour of this mode is what it does when a source is missing, not what it
does when everything works.
"""

from __future__ import annotations

import time

import pytest
from research_fixtures import (
    QUERY,
    article,
    blocked_page,
    deep_pages,
    github_payload,
    json_page,
    reddit_serp,
    stack_exchange_payload,
    wikipedia_payload,
)

from stc.research.adapters import (
    DEEP_SOURCES,
    GitHubAdapter,
    RedditAdapter,
    StackOverflowAdapter,
    SuperUserAdapter,
    WikipediaAdapter,
    json_payload,
    source_by_id,
)
from stc.research.browser import CancelToken, FetchResult, StaticFetcher
from stc.research.engine import ResearchEngine, SearchLimits
from stc.research.grouping import GroupingLimits, group_results
from stc.research.information import InformationCollectorEngine
from stc.research.models import SearchMode, SourceKind, SourceState
from stc.research.providers import PROVIDERS, ProviderRouter
from stc.research.queries import normalize_query, plan_deep


def plan_for_query(query: str = QUERY):
    return plan_deep(normalize_query(query))


def run_deep(pages: dict[str, str], query: str = QUERY, **kwargs):
    fetcher = StaticFetcher(pages)
    engine = ResearchEngine(lambda: fetcher, **kwargs)
    return engine.search(query, SearchMode.DEEP), fetcher


# --- the five adapters, one at a time ----------------------------------------

def test_all_five_sources_are_registered_and_distinct():
    ids = [adapter.id for adapter in DEEP_SOURCES]
    assert sorted(ids) == [
        "github", "reddit", "stackoverflow", "superuser", "wikipedia",
    ]
    assert len({adapter.name for adapter in DEEP_SOURCES}) == 5
    assert all(source_by_id(source_id) is not None for source_id in ids)


def test_the_reddit_adapter_reads_the_rendered_search_page():
    adapter = RedditAdapter()
    plan = plan_for_query()
    pages = {
        adapter.native_url(adapter.query_for(plan), 6): reddit_serp([
            ("/r/techsupport/comments/aaa111/high_cpu/", "Windows 11 high CPU after update"),
        ]),
    }
    result = adapter.search(plan, StaticFetcher(pages), None, limit=6)
    assert result.status.state is SourceState.OK
    assert result.hits[0].url.startswith("https://www.reddit.com/r/techsupport/")
    assert result.hits[0].source_kind is SourceKind.DISCUSSION


def test_the_stack_overflow_adapter_reads_the_api_and_keeps_the_metadata():
    adapter = StackOverflowAdapter()
    plan = plan_for_query()
    pages = {
        adapter.native_url(adapter.query_for(plan), 6): stack_exchange_payload([{
            "title": "Why is my CPU at 100%",
            "link": "https://stackoverflow.com/questions/1/why",
            "creation_date": 1700000000,
            "score": 14, "answer_count": 3, "is_answered": True,
            "body": "<p>Because a background service is spinning.</p>",
        }]),
    }
    result = adapter.search(plan, StaticFetcher(pages), None, limit=6)
    hit = result.hits[0]
    assert hit.url == "https://stackoverflow.com/questions/1/why"
    assert hit.published == "2023-11-14"
    assert "3 answer(s)" in hit.snippet and "background service" in hit.snippet
    assert "<p>" not in hit.snippet, "the answer body must be text, not markup"


def test_the_super_user_adapter_asks_its_own_site():
    adapter = SuperUserAdapter()
    assert "site=superuser" in adapter.native_url("x", 6)
    assert "site=stackoverflow" in StackOverflowAdapter().native_url("x", 6)


def test_the_github_adapter_reads_issues_and_names_the_project():
    adapter = GitHubAdapter()
    plan = plan_for_query()
    pages = {
        adapter.native_url(adapter.query_for(plan), 6): github_payload([{
            "title": "High CPU when idle",
            "html_url": "https://github.com/example/project/issues/42",
            "repository_url": "https://api.github.com/repos/example/project",
            "created_at": "2026-04-05T10:00:00Z",
            "state": "open", "comments": 12, "body": "It pegs one core.",
        }]),
    }
    result = adapter.search(plan, StaticFetcher(pages), None, limit=6)
    hit = result.hits[0]
    assert hit.url.endswith("/issues/42")
    assert "example/project" in hit.snippet and "open" in hit.snippet
    assert hit.published == "2026-04-05"
    assert "is%3Aissue" in adapter.native_url("x", 6)


def test_the_wikipedia_adapter_builds_article_urls_from_titles():
    adapter = WikipediaAdapter()
    plan = plan_for_query()
    pages = {
        adapter.native_url(adapter.query_for(plan), 6): wikipedia_payload([{
            "title": "CPU power management",
            "snippet": 'Cores are <span class="searchmatch">parked</span> when idle.',
            "timestamp": "2026-05-01T12:00:00Z",
        }]),
    }
    result = adapter.search(plan, StaticFetcher(pages), None, limit=6)
    hit = result.hits[0]
    assert hit.url == "https://en.wikipedia.org/wiki/CPU_power_management"
    assert "searchmatch" not in hit.snippet and "parked" in hit.snippet
    assert hit.source_kind is SourceKind.REFERENCE


def test_a_json_source_that_answers_with_a_challenge_page_is_not_parsed_as_data():
    adapter = StackOverflowAdapter()
    plan = plan_for_query()
    pages = {adapter.native_url(adapter.query_for(plan), 6): blocked_page()}
    result = adapter.search(plan, StaticFetcher(pages), None, limit=6)
    assert result.hits == [] and result.status.state is not SourceState.OK


def test_the_json_reader_survives_rubbish():
    assert json_payload(FetchResult(url="x", html="<html><body>not json</body></html>")) is None
    assert json_payload(FetchResult(url="x", html="")) is None
    assert json_payload(FetchResult(url="x", html=json_page({"a": 1}))) == {"a": 1}


# --- fallback ----------------------------------------------------------------

def test_a_source_whose_own_interface_fails_falls_back_to_a_site_search():
    adapter = RedditAdapter()
    plan = plan_for_query()
    query = adapter.query_for(plan)
    startpage = PROVIDERS["startpage"]
    site_query = f"site:reddit.com {query}"

    from research_fixtures import startpage_serp

    pages = {
        adapter.native_url(query, 6): blocked_page(),
        startpage.url_for(site_query, 6): startpage_serp([
            ("https://www.reddit.com/r/x/comments/zzz/high_cpu/",
             "High CPU on Windows 11", "A thread about it"),
        ]),
    }
    router = ProviderRouter(("startpage",))
    result = adapter.search(plan, StaticFetcher(pages), router, limit=6)

    assert result.status.state is SourceState.OK
    assert "via Startpage" in result.status.detail
    assert result.hits[0].source_name == "Reddit", "the row must keep its source identity"


def test_a_fallback_never_returns_rows_from_another_site():
    adapter = RedditAdapter()
    plan = plan_for_query()
    query = adapter.query_for(plan)
    startpage = PROVIDERS["startpage"]

    from research_fixtures import startpage_serp

    pages = {
        adapter.native_url(query, 6): blocked_page(),
        startpage.url_for(f"site:reddit.com {query}", 6): startpage_serp([
            ("https://example.org/not-reddit", "Not reddit at all", "Nope"),
        ]),
    }
    result = adapter.search(plan, StaticFetcher(pages), ProviderRouter(("startpage",)), limit=6)
    assert result.hits == []
    assert not result.status.ok


# --- the whole deep pipeline -------------------------------------------------

def test_deep_search_reaches_every_source_and_reports_each_one():
    outcome, _ = run_deep(deep_pages())
    reported = {status.source_id for status in outcome.sources}
    for adapter in DEEP_SOURCES:
        assert adapter.id in reported, f"{adapter.id} was not reported at all"
    assert all(
        status.state is SourceState.OK
        for status in outcome.sources
        if status.source_id in {adapter.id for adapter in DEEP_SOURCES}
    )


def test_deep_search_collects_more_than_web_search():
    deep, _ = run_deep(deep_pages())
    fetcher = StaticFetcher(deep_pages())
    web = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.WEB)
    assert len(deep.results) > len(web.results)
    assert len({result.hit.source_id for result in deep.results}) > 1


def test_deep_search_groups_related_findings_across_sources():
    outcome, _ = run_deep(deep_pages())
    assert outcome.findings, "deep search produced no findings"

    best = outcome.findings[0]
    assert len(best.supports) >= 2
    assert len(best.source_names) >= 2, "a finding should name every source behind it"
    assert best.diversity >= 2, "the top finding should span more than one kind of source"


def test_a_finding_quotes_a_source_rather_than_summarising_it():
    outcome, _ = run_deep(deep_pages())
    finding = outcome.findings[0]
    leader = finding.supports[0]
    haystack = " ".join(
        [leader.hit.snippet] + [passage.text for passage in leader.passages]
    )
    assert finding.statement
    assert finding.statement.rstrip("…") in haystack


def test_every_finding_keeps_the_exact_url_of_every_source():
    outcome, _ = run_deep(deep_pages())
    for finding in outcome.findings:
        for support in finding.supports:
            assert support.hit.url.startswith("http")
            assert support.hit.title
            assert support.hit.domain
            assert support.hit.source_name


def test_deep_results_are_deduplicated_across_sources():
    pages = deep_pages()
    # The same article, syndicated under two addresses.
    pages["https://mirror.example/power-plan"] = pages["https://example.org/power-plan"]
    startpage = PROVIDERS["startpage"]

    from research_fixtures import startpage_serp

    pages[startpage.url_for(QUERY, 8)] = startpage_serp([
        ("https://example.org/power-plan", "Windows 11 high CPU usage: the power plan fix",
         "A power plan setting stops the system idle process."),
        ("https://mirror.example/power-plan", "Windows 11 high CPU usage: the power plan fix",
         "A power plan setting stops the system idle process."),
    ])
    outcome, _ = run_deep(pages)
    urls = [result.hit.url for result in outcome.results]
    assert len(urls) == len(set(urls))
    assert not ("https://example.org/power-plan" in urls
                and "https://mirror.example/power-plan" in urls)


def test_source_diversity_is_measured_and_reported():
    outcome, _ = run_deep(deep_pages())
    assert outcome.stats["diversity"] > 0.5
    kinds = {result.hit.source_kind for result in outcome.results}
    assert SourceKind.DISCUSSION in kinds and SourceKind.REFERENCE in kinds


def test_relevance_ordering_puts_the_on_topic_result_first():
    outcome, _ = run_deep(deep_pages())
    assert outcome.results[0].hit.domain != "example.com"
    scores = [result.score for result in outcome.results]
    assert scores == sorted(scores, reverse=True)


def test_pages_already_supplied_by_their_source_are_not_fetched_again():
    """Stack Exchange and GitHub hand over the body; opening the page would
    spend the budget re-reading text already in hand."""
    outcome, fetcher = run_deep(deep_pages())
    assert "https://stackoverflow.com/questions/1/high-cpu" not in fetcher.requested
    assert "https://github.com/example/project/issues/42" not in fetcher.requested

    stack_results = [r for r in outcome.results if r.hit.source_id == "stackoverflow"]
    assert stack_results and stack_results[0].passages, "its content must still be shown"


# --- partial failure ---------------------------------------------------------

@pytest.mark.parametrize("broken", ["reddit", "stackoverflow", "github", "wikipedia",
                                    "superuser"])
def test_one_source_failing_does_not_take_the_others_with_it(broken):
    adapter = source_by_id(broken)
    plan = plan_for_query()
    pages = deep_pages()
    pages[adapter.native_url(adapter.query_for(plan), 6)] = blocked_page()

    outcome, _ = run_deep(pages)
    states = {status.source_id: status.state for status in outcome.sources}

    assert states[broken] is not SourceState.OK
    others = [adapter.id for adapter in DEEP_SOURCES if adapter.id != broken]
    assert any(states.get(other) is SourceState.OK for other in others)
    assert outcome.results, "a single broken source emptied the whole search"
    assert outcome.partial


def test_a_failed_source_says_why_and_is_not_counted_as_searched():
    adapter = source_by_id("github")
    plan = plan_for_query()
    pages = deep_pages()
    pages[adapter.native_url(adapter.query_for(plan), 6)] = blocked_page()

    outcome, _ = run_deep(pages)
    status = next(s for s in outcome.sources if s.source_id == "github")
    assert not status.ok and status.detail
    assert status.results == 0


def test_a_source_that_raises_is_contained():
    class Exploding(StaticFetcher):
        def fetch(self, url, *, wait_for_idle=True):
            if "api.github.com" in url:
                raise RuntimeError("boom")
            return super().fetch(url, wait_for_idle=wait_for_idle)

    fetcher = Exploding(deep_pages())
    outcome = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.DEEP)
    status = next(s for s in outcome.sources if s.source_id == "github")
    assert not status.ok
    assert outcome.results


def test_every_source_failing_is_an_honest_empty_result():
    plan = plan_for_query()
    pages = {}
    for adapter in DEEP_SOURCES:
        pages[adapter.native_url(adapter.query_for(plan), 6)] = blocked_page()
    for provider_id in ("startpage", "brave", "duckduckgo"):
        provider = PROVIDERS[provider_id]
        for variant in plan.variants:
            pages[provider.url_for(variant.text, 8)] = blocked_page()

    outcome, _ = run_deep(pages)
    assert outcome.results == [] and outcome.findings == []
    assert all(not status.ok for status in outcome.sources)
    assert not outcome.partial, "nothing succeeded, so this is a failure not a partial"


# --- budget and cancellation -------------------------------------------------

def test_cancelling_deep_search_stops_it_reaching_the_remaining_sources():
    token = CancelToken()
    calls = {"n": 0}

    class CountingFetcher(StaticFetcher):
        def fetch(self, url, *, wait_for_idle=True):
            calls["n"] += 1
            if calls["n"] >= 2:
                token.cancel()
            return super().fetch(url, wait_for_idle=wait_for_idle)

    fetcher = CountingFetcher(deep_pages())
    outcome = ResearchEngine(lambda: fetcher).search(
        QUERY, SearchMode.DEEP, cancel=token
    )
    assert outcome.cancelled
    skipped = [s for s in outcome.sources if s.state is SourceState.SKIPPED]
    assert skipped, "cancellation should leave the untouched sources marked skipped"
    assert all(s.detail for s in skipped)


def test_an_exhausted_budget_skips_the_rest_and_keeps_what_it_found():
    class SlowFetcher(StaticFetcher):
        def fetch(self, url, *, wait_for_idle=True):
            time.sleep(0.3)
            return super().fetch(url, wait_for_idle=wait_for_idle)

        def fetch_many(self, urls, *, wait_for_idle=True):
            return [self.fetch(url) for url in urls]

    limits = SearchLimits.deep()
    limits.total_budget_seconds = 1.0
    fetcher = SlowFetcher(deep_pages())
    outcome = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.DEEP, limits=limits)

    assert outcome.stats["budgetExpired"] is True
    assert any(status.state is SourceState.SKIPPED for status in outcome.sources)


def test_deep_search_is_bounded_in_pages_read():
    limits = SearchLimits.deep()
    limits.max_pages = 2
    fetcher = StaticFetcher(deep_pages())
    outcome = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.DEEP, limits=limits)
    read = sum(1 for result in outcome.results if result.extracted)
    assert read <= 2


def test_the_browser_is_closed_after_a_deep_search_that_owns_it():
    fetcher = StaticFetcher(deep_pages())
    ResearchEngine(lambda: fetcher, close_fetcher=True).search(QUERY, SearchMode.DEEP)
    assert fetcher.closed


# --- grouping in isolation ---------------------------------------------------

def test_grouping_puts_unrelated_results_in_different_groups():
    outcome, _ = run_deep(deep_pages())
    engine = InformationCollectorEngine()
    engine.prepare(QUERY, outcome.results)
    findings = group_results(outcome.results, engine, GroupingLimits())

    labels = {finding.label for finding in findings}
    assert len(findings) >= 2 and len(labels) == len(findings)


def test_grouping_never_invents_a_source():
    outcome, _ = run_deep(deep_pages())
    known = {result.hit.url for result in outcome.results}
    for finding in outcome.findings:
        for support in finding.supports:
            assert support.hit.url in known


def test_an_empty_result_set_groups_into_nothing():
    engine = InformationCollectorEngine()
    engine.prepare("anything", [])
    assert group_results([], engine) == []


# --- logging -----------------------------------------------------------------

def test_the_lifecycle_log_records_the_search_without_the_query_text(tmp_path):
    from stc.runtime.lifecycle_log import LifecycleLog

    lifecycle = LifecycleLog(tmp_path)
    fetcher = StaticFetcher(deep_pages())
    ResearchEngine(lambda: fetcher, lifecycle=lifecycle).search(QUERY, SearchMode.DEEP)

    events = [record["event"] for record in lifecycle.recent(200)]
    for expected in ("SEARCH_START", "SEARCH_MODE_SELECTED", "SEARCH_QUERY_NORMALIZED",
                     "DEEP_SOURCE_STARTED", "RESULTS_COLLECTED", "PAGE_FETCHED",
                     "CONTENT_EXTRACTED", "RESULT_SCORED", "FINDINGS_GROUPED",
                     "SEARCH_COMPLETE"):
        assert expected in events, f"{expected} was never recorded"

    written = (tmp_path / "lifecycle.log").read_text(encoding="utf-8")
    assert "windows" not in written.lower(), "the query text reached the log"


def test_a_failed_search_is_logged_as_failed(tmp_path):
    from stc.runtime.lifecycle_log import LifecycleLog

    lifecycle = LifecycleLog(tmp_path)
    ResearchEngine(lambda: StaticFetcher({}), lifecycle=lifecycle).search("a", SearchMode.WEB)
    assert any(record["event"] == "SEARCH_FAILED" for record in lifecycle.recent(50))


def test_article_helper_is_realistic_enough_to_be_a_fair_test():
    """The fixtures must contain the noise extraction claims to remove."""
    html = article("T", ["Body."])
    assert "cookie-banner" in html and "site-footer" in html and "<nav" in html
