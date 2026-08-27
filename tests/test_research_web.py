"""Web Search: the fast mode, end to end and stage by stage.

Every test here runs the real pipeline. The only thing replaced is the
browser, which is handed saved pages — so normalisation, provider selection,
result parsing, extraction, scoring, de-duplication and caching are all the
production code paths, and none of them touch the network.
"""

from __future__ import annotations

import time

import pytest
from research_fixtures import (
    QUERY,
    article,
    blocked_page,
    brave_serp,
    startpage_serp,
    web_pages,
)

from stc.research.browser import FetchResult, StaticFetcher, looks_blocked
from stc.research.cache import CacheLimits, SearchCache
from stc.research.collector import CollectorLimits, ResultCollector
from stc.research.engine import ResearchEngine, SearchLimits
from stc.research.extraction import ExtractionLimits, extract_document
from stc.research.models import SearchHit, SearchMode, SourceKind, SourceState
from stc.research.providers import PROVIDERS, ProviderRouter, parse_generic
from stc.research.queries import normalize_query, plan_deep, plan_web
from stc.research.security import canonical_url, domain_of, is_safe_url, redirect_target

# --- query normalisation -----------------------------------------------------

def test_normalisation_cleans_without_rewriting():
    normalized = normalize_query("  Please  find me   windows 11 high   cpu usage?? ")
    assert normalized.text == "windows 11 high cpu usage"
    assert "11" in normalized.text, "a version number is part of the question"


def test_normalisation_keeps_technical_shapes_intact():
    for raw, expected in [
        ("C++ move semantics", "C++ move semantics"),
        ("asyncio.run RuntimeError", "asyncio.run RuntimeError"),
        ("windows-11 22H2 0x80070005", "windows-11 22H2 0x80070005"),
    ]:
        assert normalize_query(raw).text == expected


def test_quoted_phrases_survive_and_are_recorded():
    normalized = normalize_query('error "event loop is closed" in python')
    assert normalized.phrases == ["event loop is closed"]
    assert "event loop is closed" in normalized.text


def test_repeated_terms_are_collapsed_but_stop_words_are_not():
    normalized = normalize_query("windows update error windows update")
    assert normalized.text == "windows update error"


def test_percent_encoded_queries_are_decoded():
    assert normalize_query("windows%2011%20high%20cpu").text == "windows 11 high cpu"


def test_a_url_in_the_query_is_left_alone():
    normalized = normalize_query("https://example.org/a%20b?x=1")
    assert normalized.urls == ["https://example.org/a%20b?x=1"]
    assert "%20" in normalized.text


def test_a_query_below_the_minimum_is_refused_before_a_browser_starts():
    fetcher = StaticFetcher({})
    outcome = ResearchEngine(lambda: fetcher).search("a", SearchMode.WEB)
    assert outcome.error and not outcome.results
    assert fetcher.requested == [], "nothing should have been fetched"


# --- planning ----------------------------------------------------------------

def test_web_mode_asks_exactly_one_query():
    plan = plan_web(normalize_query("windows 11 high cpu usage"))
    assert [variant.purpose for variant in plan.variants] == ["base"]


def test_deep_mode_adds_a_troubleshooting_variant_only_for_a_problem():
    problem = plan_deep(normalize_query("outlook crashes on startup"))
    assert any(variant.purpose == "troubleshooting" for variant in problem.variants)

    reference = plan_deep(normalize_query("global interpreter lock"))
    assert all(variant.purpose != "troubleshooting" for variant in reference.variants)


def test_deep_mode_never_drops_the_original_query():
    plan = plan_deep(normalize_query("outlook crashes on startup"))
    assert plan.variants[0].purpose == "base"
    assert plan.variants[0].text == "outlook crashes on startup"


# --- URL safety --------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "file:///C:/Windows/System32/drivers/etc/hosts",
    "javascript:alert(1)",
    "data:text/html,<h1>hi</h1>",
    "http://127.0.0.1:8080/admin",
    "http://localhost/status",
    "http://192.168.1.1/",
    "https://user:secret@example.org/",
    "ms-settings:privacy",
    "",
])
def test_unsafe_urls_are_refused(url):
    assert not is_safe_url(url)


@pytest.mark.parametrize("url", [
    "https://example.org/page",
    "http://example.org/page?q=1",
    "https://en.wikipedia.org/wiki/Python_(programming_language)",
])
def test_safe_urls_are_allowed(url):
    assert is_safe_url(url)


def test_the_browser_refuses_an_unsafe_url_without_fetching_it():
    fetcher = StaticFetcher({"file:///C:/secret.txt": "<html>secret</html>"})
    result = fetcher.fetch("file:///C:/secret.txt")
    assert not result.ok and result.error == "unsafe url"


def test_tracking_parameters_do_not_make_two_urls_look_different():
    left = canonical_url("https://example.org/a?utm_source=x&id=7")
    right = canonical_url("https://www.example.org/a/?id=7")
    assert left == right


def test_a_provider_redirect_is_unwrapped_to_the_real_address():
    wrapped = (
        "https://www.bing.com/ck/a?!&&p=1&u=a1aHR0cHM6Ly9leGFtcGxlLm9yZy9wYWdl&ntb=1"
    )
    assert redirect_target(wrapped) == "https://example.org/page"


# --- providers ---------------------------------------------------------------

def test_every_provider_builds_a_safe_url_carrying_the_query():
    for provider in PROVIDERS.values():
        url = provider.url_for("windows 11 high cpu", 10)
        assert is_safe_url(url), provider.id
        assert "windows" in url.lower(), provider.id


def test_a_provider_parses_its_own_result_page():
    rows = [("https://example.org/a", "A title", "A snippet")]
    hits = PROVIDERS["startpage"].parse(startpage_serp(rows), "https://www.startpage.com/")
    assert [hit.url for hit in hits] == ["https://example.org/a"]
    assert hits[0].title == "A title" and hits[0].domain == "example.org"


def test_a_provider_never_returns_its_own_navigation_as_a_result():
    html = (
        '<html><body><div class="result">'
        '<a class="result-link" href="https://www.startpage.com/settings">'
        "<h2>Settings</h2></a></div></body></html>"
    )
    assert PROVIDERS["startpage"].parse(html, "https://www.startpage.com/") == []


def test_a_reshuffled_result_page_still_yields_results():
    """The generic parser is the safety net for markup that changed."""
    html = (
        "<html><body><div class='mystery-wrapper'>"
        "<a href='https://example.org/one'>A perfectly good result title</a>"
        "<a href='https://example.net/two'>Another good result title here</a>"
        "<a href='https://www.startpage.com/next'>Next</a>"
        "</div></body></html>"
    )
    assert PROVIDERS["startpage"].parse(html, "https://www.startpage.com/") == []
    hits = parse_generic(html, "https://www.startpage.com/", "startpage", "Startpage")
    assert [hit.domain for hit in hits] == ["example.org", "example.net"]


def test_the_router_falls_back_when_the_first_provider_is_blocked():
    startpage = PROVIDERS["startpage"]
    brave = PROVIDERS["brave"]
    rows = [("https://example.org/a", "A title", "A snippet")]
    fetcher = StaticFetcher({
        startpage.url_for(QUERY, 10): blocked_page(),
        brave.url_for(QUERY, 10): brave_serp(rows),
    })
    router = ProviderRouter(("startpage", "brave"))
    response = router.search(QUERY, fetcher, limit=10)

    assert response.ok and response.provider_id == "brave"
    states = {attempt.provider_id: attempt.state for attempt in router.attempts}
    assert states["startpage"] is SourceState.BLOCKED


def test_a_blocked_provider_is_not_asked_again_immediately():
    startpage = PROVIDERS["startpage"]
    fetcher = StaticFetcher({startpage.url_for(QUERY, 10): blocked_page()})
    router = ProviderRouter(("startpage",))
    router.search(QUERY, fetcher, limit=10)
    before = len(fetcher.requested)
    router.search(QUERY, fetcher, limit=10)
    assert len(fetcher.requested) == before, "a cooling provider was asked again"


def test_a_provider_that_ignores_a_site_restriction_contributes_nothing():
    """Measured behaviour, guarded: some engines answer a `site:` query with
    results from everywhere, which is worse than refusing."""
    brave = PROVIDERS["brave"]
    query = "site:reddit.com windows 11 high cpu usage"
    fetcher = StaticFetcher({
        brave.url_for(query, 6): brave_serp([
            ("https://example.org/not-reddit", "Unrelated page", "Nothing to do with it"),
        ]),
    })
    response = ProviderRouter(("brave",)).search(
        query, fetcher, limit=6, expect_domain="reddit.com"
    )
    assert not response.ok and response.state is SourceState.EMPTY


# --- extraction --------------------------------------------------------------

def test_extraction_keeps_the_content_and_drops_the_furniture():
    html = article("A title", ["Sentence one about the subject at hand, at length. " * 2])
    document = extract_document(html, "https://example.org/a")
    assert document.ok
    text = document.text.lower()
    assert "subject at hand" in text
    assert "cookies" not in text and "all rights reserved" not in text


def test_extraction_reads_the_publication_date_only_when_the_page_states_one():
    dated = extract_document(
        article("T", ["Body text long enough to be kept as a paragraph here."], "2026-02-11"),
        "https://example.org/a",
    )
    undated = extract_document(
        article("T", ["Body text long enough to be kept as a paragraph here."]),
        "https://example.org/b",
    )
    assert dated.published == "2026-02-11"
    assert undated.published == ""


def test_extraction_drops_a_navigation_block_by_link_density():
    html = (
        "<html><body><main><div>"
        + "".join(f'<a href="/p{i}">Link number {i} in a long navigation list</a>'
                  for i in range(12))
        + "</div><p>" + "A real paragraph of prose with something to say. " * 3
        + "</p></main></body></html>"
    )
    document = extract_document(html, "https://example.org/a")
    assert document.ok
    assert "real paragraph" in document.text
    assert "Link number 4" not in document.text


def test_extraction_is_bounded():
    long_body = ["A sentence that repeats and repeats and repeats. " * 20] * 40
    document = extract_document(
        article("T", long_body),
        "https://example.org/a",
        limits=ExtractionLimits(max_chars=2000),
    )
    assert document.char_count <= 4000


def test_an_empty_or_broken_page_is_reported_not_invented():
    document = extract_document("", "https://example.org/a")
    assert not document.ok and document.failure
    assert document.paragraphs == []


def test_a_challenge_page_is_recognised_as_a_refusal():
    assert looks_blocked(blocked_page(), 200)
    assert looks_blocked("<html>fine</html>", 429)
    assert not looks_blocked("<html>fine</html>", 200)


# --- collection and de-duplication -------------------------------------------

def _hit(url: str, title: str = "A title", source: str = "startpage") -> SearchHit:
    return SearchHit(
        url=url, title=title, domain=domain_of(url), source_id=source,
        source_name=source, source_kind=SourceKind.WEB,
    )


def test_the_collector_keeps_one_row_per_page():
    collector = ResultCollector()
    assert collector.add(_hit("https://example.org/a?utm_source=x"))
    assert not collector.add(_hit("https://www.example.org/a/"))
    assert collector.stats.duplicate_url == 1


def test_the_collector_caps_one_domain():
    collector = ResultCollector(CollectorLimits(max_per_domain=2))
    for index in range(5):
        collector.add(_hit(f"https://example.org/{index}", f"Distinct title {index}"))
    assert len(collector) == 2 and collector.stats.domain_capped == 3


def test_the_collector_refuses_an_unsafe_row():
    collector = ResultCollector()
    assert not collector.add(_hit("file:///C:/secret.txt"))
    assert collector.stats.unsafe == 1


def test_near_duplicate_titles_from_one_domain_collapse():
    collector = ResultCollector()
    collector.add(_hit("https://example.org/a", "Windows 11 high CPU usage fix guide"))
    added = collector.add(_hit("https://example.org/b", "Windows 11 high CPU usage fix guide"))
    assert not added and collector.stats.duplicate_title == 1


# --- the whole web pipeline --------------------------------------------------

@pytest.fixture()
def web_engine():
    fetcher = StaticFetcher(web_pages())
    return ResearchEngine(lambda: fetcher), fetcher


def test_a_web_search_returns_ranked_results_with_their_sources(web_engine):
    engine, _ = web_engine
    outcome = engine.search(QUERY, SearchMode.WEB)

    assert outcome.results, "the search found nothing"
    for result in outcome.results:
        assert result.hit.url.startswith("https://")
        assert result.hit.title and result.hit.domain and result.hit.source_name

    scores = [result.score for result in outcome.results]
    assert scores == sorted(scores, reverse=True)


def test_the_best_result_is_the_relevant_one_not_the_first_one(web_engine):
    """The provider ranked an advert first; the ranker must not agree."""
    engine, _ = web_engine
    outcome = engine.search(QUERY, SearchMode.WEB)
    assert outcome.results[0].hit.domain == "example.org"
    assert outcome.results[-1].hit.domain == "example.com"


def test_a_result_carries_a_passage_taken_from_the_page(web_engine):
    engine, _ = web_engine
    outcome = engine.search(QUERY, SearchMode.WEB)
    best = outcome.results[0]
    assert best.extracted and best.passages
    assert best.best_passage in " ".join(best.document.paragraphs)


def test_scoring_is_explainable(web_engine):
    engine, _ = web_engine
    outcome = engine.search(QUERY, SearchMode.WEB)
    signals = outcome.results[0].signals
    for name in ("queryCoverage", "contentRelevance", "titleMatch", "sourceFit",
                 "contentQuality", "freshness", "positionPrior"):
        assert name in signals


def test_page_reads_are_bounded_by_the_limit():
    fetcher = StaticFetcher(web_pages())
    engine = ResearchEngine(lambda: fetcher)
    limits = SearchLimits.web()
    limits.max_pages = 1
    outcome = engine.search(QUERY, SearchMode.WEB, limits=limits)
    assert sum(1 for result in outcome.results if result.extracted) == 1


def test_a_page_that_will_not_load_still_leaves_a_usable_result():
    pages = web_pages()
    pages["https://example.org/power-plan"] = blocked_page()
    fetcher = StaticFetcher(pages)
    outcome = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.WEB)

    blocked = [r for r in outcome.results if r.hit.url == "https://example.org/power-plan"]
    assert blocked, "the result disappeared because its page refused us"
    assert not blocked[0].extracted
    assert blocked[0].note
    assert blocked[0].best_passage, "the search snippet should still be shown"


def test_every_provider_failing_produces_an_honest_empty_result():
    startpage = PROVIDERS["startpage"]
    fetcher = StaticFetcher({startpage.url_for(QUERY, 10): blocked_page()})
    outcome = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.WEB)

    assert outcome.results == []
    assert outcome.sources and all(not status.ok for status in outcome.sources)
    assert not outcome.to_dict()["ok"]


def test_a_search_never_claims_a_source_it_did_not_reach():
    fetcher = StaticFetcher({})
    outcome = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.WEB)
    assert all(status.state is not SourceState.OK for status in outcome.sources)


# --- cancellation, budget and cleanup ----------------------------------------

def test_cancelling_stops_the_search_and_says_so():
    from stc.research.browser import CancelToken

    token = CancelToken()
    token.cancel()
    fetcher = StaticFetcher(web_pages())
    outcome = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.WEB, cancel=token)
    assert outcome.cancelled


def test_an_exhausted_budget_returns_what_it_has():
    class SlowFetcher(StaticFetcher):
        def fetch(self, url, *, wait_for_idle=True):
            time.sleep(0.35)
            return super().fetch(url, wait_for_idle=wait_for_idle)

        def fetch_many(self, urls, *, wait_for_idle=True):
            return [self.fetch(url) for url in urls]

    limits = SearchLimits.web()
    limits.total_budget_seconds = 1.0
    fetcher = SlowFetcher(web_pages())
    outcome = ResearchEngine(lambda: fetcher).search(QUERY, SearchMode.WEB, limits=limits)

    assert outcome.results, "a timed-out search should still return its rows"
    assert outcome.stats["budgetExpired"] is True


def test_the_browser_is_closed_when_the_engine_owns_it():
    fetcher = StaticFetcher(web_pages())
    engine = ResearchEngine(lambda: fetcher, close_fetcher=True)
    engine.search(QUERY, SearchMode.WEB)
    assert fetcher.closed


# --- caching -----------------------------------------------------------------

def test_a_repeated_search_reuses_the_cache_instead_of_the_network(tmp_path):
    cache = SearchCache(tmp_path, CacheLimits(persist=False))
    fetcher = StaticFetcher(web_pages())
    engine = ResearchEngine(lambda: fetcher, cache=cache)

    engine.search(QUERY, SearchMode.WEB)
    first = len(fetcher.requested)
    engine.search(QUERY, SearchMode.WEB)

    assert len(fetcher.requested) == first, "the second search went to the network"
    assert cache.stats.hits > 0


def test_refresh_ignores_the_cached_pages(tmp_path):
    cache = SearchCache(tmp_path, CacheLimits(persist=False))
    fetcher = StaticFetcher(web_pages())
    engine = ResearchEngine(lambda: fetcher, cache=cache)

    engine.search(QUERY, SearchMode.WEB)
    first = len(fetcher.requested)
    engine.search(QUERY, SearchMode.WEB, refresh=True)
    assert len(fetcher.requested) > first


def test_the_cache_is_bounded_and_expires(tmp_path):
    cache = SearchCache(tmp_path, CacheLimits(max_entries=5, ttl_seconds=1, persist=False))
    for index in range(20):
        cache.put(f"key{index}", {"value": index})
    assert cache.status()["entries"] <= 5

    cache.put("short", {"value": 1}, ttl=0.01)
    time.sleep(0.05)
    assert cache.get("short") is None
    assert cache.stats.expired >= 1


def test_clearing_the_cache_removes_the_file(tmp_path):
    cache = SearchCache(tmp_path, CacheLimits())
    cache.put("key", {"value": 1})
    cache.flush()
    path = tmp_path / "research_cache.json"
    assert path.exists()
    cache.clear()
    assert not path.exists() and cache.status()["entries"] == 0


def test_a_cache_entry_never_holds_the_raw_html(tmp_path):
    cache = SearchCache(tmp_path, CacheLimits())
    fetcher = StaticFetcher(web_pages())
    ResearchEngine(lambda: fetcher, cache=cache).search(QUERY, SearchMode.WEB)
    cache.flush()
    stored = (tmp_path / "research_cache.json").read_text(encoding="utf-8")
    assert "<html" not in stored and "cookie-banner" not in stored


# --- the fetcher contract ----------------------------------------------------

def test_fetch_many_preserves_order_and_never_raises():
    fetcher = StaticFetcher({"https://example.org/a": "<html><body>ok</body></html>"})
    results = fetcher.fetch_many([
        "https://example.org/a", "https://example.org/missing", "file:///etc/passwd",
    ])
    assert [result.url for result in results] == [
        "https://example.org/a", "https://example.org/missing", "file:///etc/passwd",
    ]
    assert isinstance(results[1], FetchResult) and not results[1].ok
