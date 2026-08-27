"""The five deep-search sources, each isolated from the others.

Deep search is not "web search with more results" — it asks five specific
places the same question, because who is answering changes what the answer is
worth. Reddit has people describing what happened to them; Stack Overflow and
Super User have a question with an accepted answer and a vote count; GitHub
has the maintainers of the actual software; Wikipedia has the definition the
other four assume you already know.

Each adapter is independent by construction: it owns its endpoint, its parser
and its fallback, it returns its own `SourceStatus`, and the engine calls it
inside its own try/except. One site changing its markup, rate-limiting us, or
disappearing entirely takes out one row of the source table and nothing else.

Two strategies per source, always in this order:

1. **The source's own interface.** Where a site publishes a documented read
   interface, that is what is used — Stack Exchange, GitHub and MediaWiki all
   do, and their JSON carries what scraping cannot: creation dates, vote and
   answer counts, issue state, and the question body itself. It is also the
   polite way to ask.
2. **A site-restricted web search.** When the native route fails, the query is
   put to the provider router as `site:<domain> <query>`, and every row whose
   domain does not match is dropped. Only providers that actually honour the
   operator are used, and a provider that quietly ignores it cannot contribute
   a result that looks like it came from Reddit but did not.

If both fail the adapter says so. Nothing here ever reports a source as
searched because it was on the list.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from stc.core.logging_setup import get_logger
from stc.research.browser import Fetcher, FetchResult
from stc.research.dom import parse_html, text_of
from stc.research.models import SearchHit, SourceKind, SourceState, SourceStatus
from stc.research.providers import ProviderRouter
from stc.research.queries import QueryPlan
from stc.research.security import absolute_url, encode_query, is_safe_url
from stc.research.textkit import collapse, truncate

_log = get_logger("research.adapters")

SNIPPET_LIMIT = 700
"""Longer than a provider snippet on purpose: when a source hands over the
body of a question or an issue, that text *is* the source's content, and it is
the passage the information collector will work from."""

_JSON_START = re.compile(r"[\[{]")


@dataclass(slots=True)
class AdapterResult:
    """One source's contribution, successful or not."""

    status: SourceStatus
    hits: list[SearchHit] = field(default_factory=list)


def json_payload(fetch: FetchResult) -> Any | None:
    """Read a JSON document out of a page the browser rendered.

    Chromium wraps a JSON response in `<html><body><pre>…</pre></body></html>`,
    so the text of the document is the payload. Falling back to the first
    brace onwards covers the case where a proxy or an error page has added a
    line of its own.
    """
    if not fetch.html:
        return None
    text = text_of(fetch.html, max_chars=600_000)
    for candidate in (text, fetch.html):
        if not candidate:
            continue
        match = _JSON_START.search(candidate)
        if match is None:
            continue
        try:
            return json.loads(candidate[match.start():])
        except (json.JSONDecodeError, ValueError):
            continue
    return None


def _epoch_date(value: Any) -> str:
    try:
        moment = datetime.fromtimestamp(float(value), tz=UTC)
    except (TypeError, ValueError, OSError):
        return ""
    return moment.date().isoformat()


def _iso_date(value: Any) -> str:
    text = str(value or "")
    return text[:10] if len(text) >= 10 and text[4] == "-" else ""


class SourceAdapter:
    """One deep-search source."""

    id = ""
    name = ""
    domain = ""
    kind = SourceKind.WEB
    prefers = "base"
    """Which planned query variant suits this source: "base",
    "troubleshooting" or "core"."""

    needs_idle = False
    """Whether the native page needs its JavaScript to settle before reading."""

    # --- template ------------------------------------------------------------

    def query_for(self, plan: QueryPlan) -> str:
        for variant in plan.variants:
            if variant.purpose == self.prefers:
                return variant.text
        return plan.primary

    def search(
        self,
        plan: QueryPlan,
        fetcher: Fetcher,
        router: ProviderRouter | None = None,
        limit: int = 6,
    ) -> AdapterResult:
        """Ask this source, then fall back, then report honestly."""
        query = self.query_for(plan)
        started = time.monotonic()
        status = SourceStatus(source_id=self.id, name=self.name, query=query)

        detail = ""
        try:
            fetch = fetcher.fetch(self.native_url(query, limit), wait_for_idle=self.needs_idle)
            if fetch.error:
                detail = fetch.error
            elif fetch.blocked:
                detail = f"the site refused the request (HTTP {fetch.status or '?'})"
            else:
                hits = self.parse_native(fetch, limit)
                if hits:
                    status.state = SourceState.OK
                    status.results = len(hits)
                    status.duration_ms = int((time.monotonic() - started) * 1000)
                    return AdapterResult(status, self._finish(hits, query, limit))
                detail = "the source returned no matching rows"
        except Exception as exc:  # pragma: no cover - defensive
            _log.exception("%s adapter raised", self.id)
            detail = f"{type(exc).__name__}: {exc}"[:140]

        if router is not None and self.domain:
            response = router.search(
                f"site:{self.domain} {query}",
                fetcher,
                limit=limit,
                needs_operators=True,
                expect_domain=self.domain,
                max_providers=2,
            )
            if response.ok:
                for hit in response.hits:
                    hit.source_id = self.id
                    hit.source_name = self.name
                    hit.source_kind = self.kind
                status.state = SourceState.OK
                status.results = len(response.hits)
                status.detail = f"via {response.name} ({detail})" if detail else (
                    f"via {response.name}"
                )
                status.duration_ms = int((time.monotonic() - started) * 1000)
                return AdapterResult(status, self._finish(response.hits, query, limit))
            detail = detail or response.detail

        status.state = (
            SourceState.EMPTY if "no matching rows" in detail else SourceState.FAILED
        )
        status.detail = detail or "no results"
        status.duration_ms = int((time.monotonic() - started) * 1000)
        return AdapterResult(status, [])

    def _finish(self, hits: list[SearchHit], query: str, limit: int) -> list[SearchHit]:
        kept = [hit for hit in hits if is_safe_url(hit.url)][:limit]
        for rank, hit in enumerate(kept, start=1):
            hit.rank = rank
            hit.query = query
            hit.source_id = self.id
            hit.source_name = self.name
            hit.source_kind = self.kind
        return kept

    # --- to implement --------------------------------------------------------

    def native_url(self, query: str, limit: int) -> str:  # pragma: no cover - abstract
        raise NotImplementedError

    def parse_native(
        self, fetch: FetchResult, limit: int
    ) -> list[SearchHit]:  # pragma: no cover - abstract
        raise NotImplementedError

    def _hit(self, url: str, title: str, snippet: str = "", published: str = "") -> SearchHit:
        return SearchHit(
            url=url,
            title=truncate(collapse(title), 200),
            snippet=truncate(collapse(snippet), SNIPPET_LIMIT),
            domain=self.domain,
            source_id=self.id,
            source_name=self.name,
            source_kind=self.kind,
            published=published,
        )


# --- Stack Exchange family ---------------------------------------------------

class StackExchangeAdapter(SourceAdapter):
    """Stack Overflow and Super User, which are the same software.

    The API is used rather than the site, and the difference is not politeness
    alone: the search pages are behind a bot challenge on this machine, while
    the API answers in 300 ms with the question body, the score, the answer
    count and the creation date — every one of which the ranker can use and
    none of which is on the search page.
    """

    site = ""
    kind = SourceKind.TECHNICAL_QA

    def native_url(self, query: str, limit: int) -> str:
        return (
            "https://api.stackexchange.com/2.3/search/advanced"
            f"?order=desc&sort=relevance&q={encode_query(query)}"
            f"&site={self.site}&pagesize={max(1, min(20, limit))}&filter=withbody"
        )

    def parse_native(self, fetch: FetchResult, limit: int) -> list[SearchHit]:
        payload = json_payload(fetch)
        if not isinstance(payload, dict):
            return []
        hits: list[SearchHit] = []
        for item in payload.get("items", [])[:limit]:
            link = str(item.get("link", ""))
            title = str(item.get("title", ""))
            if not link or not title:
                continue
            body = text_of(str(item.get("body", "")), max_chars=40_000)
            answers = int(item.get("answer_count", 0) or 0)
            score = int(item.get("score", 0) or 0)
            accepted = " answer accepted," if item.get("is_answered") else ""
            summary = f"{answers} answer(s),{accepted} score {score}. {body}"
            hits.append(self._hit(
                link,
                title,
                summary,
                published=_epoch_date(item.get("creation_date")),
            ))
        return hits


class StackOverflowAdapter(StackExchangeAdapter):
    id = "stackoverflow"
    name = "Stack Overflow"
    domain = "stackoverflow.com"
    site = "stackoverflow"
    prefers = "base"


class SuperUserAdapter(StackExchangeAdapter):
    id = "superuser"
    name = "Super User"
    domain = "superuser.com"
    site = "superuser"
    prefers = "troubleshooting"


# --- GitHub ------------------------------------------------------------------

class GitHubAdapter(SourceAdapter):
    """Issues and discussions on the projects themselves.

    `is:issue` keeps pull requests out of a result set that is meant to be
    about problems people reported. The unauthenticated search endpoint allows
    ten requests a minute, which one deep search uses one of.
    """

    id = "github"
    name = "GitHub"
    domain = "github.com"
    kind = SourceKind.ISSUE_TRACKER
    prefers = "base"

    def native_url(self, query: str, limit: int) -> str:
        return (
            "https://api.github.com/search/issues"
            f"?q={encode_query(query + ' is:issue')}"
            f"&per_page={max(1, min(20, limit))}"
        )

    def parse_native(self, fetch: FetchResult, limit: int) -> list[SearchHit]:
        payload = json_payload(fetch)
        if not isinstance(payload, dict):
            return []
        hits: list[SearchHit] = []
        for item in payload.get("items", [])[:limit]:
            url = str(item.get("html_url", ""))
            title = str(item.get("title", ""))
            if not url or not title:
                continue
            repository = str(item.get("repository_url", "")).rsplit("/", 2)
            project = "/".join(repository[-2:]) if len(repository) >= 2 else ""
            state = str(item.get("state", ""))
            comments = int(item.get("comments", 0) or 0)
            body = collapse(str(item.get("body", "") or ""))
            summary = f"{project} · {state}, {comments} comment(s). {body}"
            hits.append(self._hit(
                url, title, summary, published=_iso_date(item.get("created_at"))
            ))
        return hits


# --- Wikipedia ---------------------------------------------------------------

class WikipediaAdapter(SourceAdapter):
    """Definitions and background, through the MediaWiki search API."""

    id = "wikipedia"
    name = "Wikipedia"
    domain = "en.wikipedia.org"
    kind = SourceKind.REFERENCE
    prefers = "core"

    def native_url(self, query: str, limit: int) -> str:
        return (
            "https://en.wikipedia.org/w/api.php?action=query&list=search"
            f"&srsearch={encode_query(query)}&format=json"
            f"&srlimit={max(1, min(20, limit))}&srprop=snippet|timestamp|wordcount"
        )

    def parse_native(self, fetch: FetchResult, limit: int) -> list[SearchHit]:
        payload = json_payload(fetch)
        if not isinstance(payload, dict):
            return []
        results = payload.get("query", {}).get("search", [])
        hits: list[SearchHit] = []
        for item in results[:limit]:
            title = str(item.get("title", ""))
            if not title:
                continue
            slug = title.replace(" ", "_")
            # The snippet is HTML with the matched terms marked up; the markup
            # is the API's, not the article's, so it is stripped rather than
            # shown.
            snippet = text_of(str(item.get("snippet", "")))
            hits.append(self._hit(
                f"https://en.wikipedia.org/wiki/{encode_query(slug)}",
                title,
                snippet,
                published=_iso_date(item.get("timestamp")),
            ))
        return hits


# --- Reddit ------------------------------------------------------------------

class RedditAdapter(SourceAdapter):
    """What people actually did, in their own words.

    Reddit has no usable read interface for an anonymous client — the JSON
    endpoints answer with a network-security page — so this reads the search
    results the browser renders. `needs_idle` is true because that list is
    built by JavaScript after the document loads; without the wait the page is
    a shell.
    """

    id = "reddit"
    name = "Reddit"
    domain = "reddit.com"
    kind = SourceKind.DISCUSSION
    prefers = "troubleshooting"
    needs_idle = True

    def native_url(self, query: str, limit: int) -> str:
        return f"https://www.reddit.com/search/?q={encode_query(query)}&sort=relevance"

    def parse_native(self, fetch: FetchResult, limit: int) -> list[SearchHit]:
        tree = parse_html(fetch.html, max_chars=900_000)
        base = fetch.final_url or fetch.url
        hits: list[SearchHit] = []
        seen: set[str] = set()

        anchors = tree.find_all("a", attrs={"data-testid": "post-title"})
        if not anchors:
            anchors = [
                anchor for anchor in tree.find_all("a")
                if "/comments/" in anchor.get("href")
            ]

        for anchor in anchors:
            href = absolute_url(base, anchor.get("href"))
            if not href or "/comments/" not in href or href in seen:
                continue
            title = collapse(anchor.get("aria-label") or anchor.text())
            if len(title) < 8:
                continue
            seen.add(href)
            subreddit = self._subreddit(href)
            hits.append(self._hit(href, title, subreddit))
            if len(hits) >= limit:
                break
        return hits

    @staticmethod
    def _subreddit(url: str) -> str:
        parts = url.split("/r/", 1)
        if len(parts) != 2:
            return ""
        name = parts[1].split("/", 1)[0]
        return f"r/{name}" if name else ""


DEEP_SOURCES: tuple[SourceAdapter, ...] = (
    RedditAdapter(),
    StackOverflowAdapter(),
    GitHubAdapter(),
    WikipediaAdapter(),
    SuperUserAdapter(),
)
"""The order deep search reports progress in, and the order the source table
is drawn in. Reddit first because it is the slowest — it is the one source
that needs a rendered page — so starting it first overlaps its wait with the
four API calls behind it."""


def source_by_id(source_id: str) -> SourceAdapter | None:
    for adapter in DEEP_SOURCES:
        if adapter.id == source_id:
            return adapter
    return None
