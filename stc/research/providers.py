"""Web search providers, and the router that picks one.

The engine never names a provider. It asks the router for results and gets
back whichever provider answered, along with the honest record of the ones
that did not — which matters, because on any given day one of them will be
rate-limiting, showing a challenge page, or quietly returning results for a
different query. That is not a defect to be worked around once; it is the
normal weather of public search endpoints, and the reason this file is a list
of interchangeable parsers rather than one hard-wired engine.

Three decisions worth keeping:

* **Each provider is a URL builder and a parser over HTML, nothing more.** No
  provider owns a browser, a session, or a retry policy. That belongs to the
  router and the fetcher, so a new provider is about thirty lines and cannot
  introduce a new failure mode.
* **A parse that finds nothing falls through to a generic one.** Result pages
  are reshuffled without notice and a class name is not a contract. The
  generic parser reads the outbound links of the page and is deliberately
  dumber than the specific ones — it produces worse titles, and it produces
  them when the alternative is nothing at all.
* **`site:` is a capability, not an assumption.** Bing, for one, currently
  returns unrelated results for a site-restricted query rather than refusing
  it, so providers declare whether they honour operators and the deep
  adapters only fall back to the ones that do. A result whose domain does not
  match what was asked for is dropped rather than shown.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from stc.core.logging_setup import get_logger
from stc.research.browser import Fetcher, FetchResult, looks_blocked
from stc.research.dom import parse_html
from stc.research.models import SearchHit, SourceKind, SourceState
from stc.research.security import (
    canonical_url,
    domain_of,
    encode_query,
    is_safe_url,
    redirect_target,
)
from stc.research.textkit import collapse, detect_date, truncate

_log = get_logger("research.providers")

SNIPPET_LIMIT = 320
COOLDOWN_SECONDS = 180.0
"""How long a provider is left alone after refusing us. Long enough that a
deep search's five source queries do not all walk into the same rate limit,
short enough that the next search is not permanently poorer for it."""


@dataclass(slots=True)
class ProviderResponse:
    """What one provider produced for one query."""

    provider_id: str
    name: str
    hits: list[SearchHit] = field(default_factory=list)
    state: SourceState = SourceState.OK
    detail: str = ""
    duration_ms: int = 0
    url: str = ""

    @property
    def ok(self) -> bool:
        return self.state is SourceState.OK and bool(self.hits)


class SearchProvider:
    """One public search endpoint."""

    id = ""
    name = ""
    supports_operators = True
    """Whether `site:` and quoted phrases are honoured rather than ignored."""

    result_path = ""

    def url_for(self, query: str, limit: int) -> str:  # pragma: no cover - overridden
        raise NotImplementedError

    def parse(self, html: str, page_url: str) -> list[SearchHit]:  # pragma: no cover
        raise NotImplementedError

    # --- shared helpers ------------------------------------------------------

    def _hit(
        self,
        url: str,
        title: str,
        snippet: str = "",
        rank: int = 0,
        published: str = "",
    ) -> SearchHit | None:
        """Build a hit, or refuse the row.

        A row is refused when its address is not safe to open, when it points
        back at the provider (navigation, "more results", the cache link), or
        when it has no title — all three produce a result the user cannot use
        and the ranker cannot score.
        """
        target = redirect_target((url or "").strip())
        if not is_safe_url(target):
            return None
        domain = domain_of(target)
        if not domain or domain in self._own_domains:
            return None
        title = collapse(title)
        if not title:
            return None
        return SearchHit(
            url=target,
            title=truncate(title, 180),
            snippet=truncate(collapse(snippet), SNIPPET_LIMIT),
            domain=domain,
            source_id=self.id,
            source_name=self.name,
            source_kind=SourceKind.WEB,
            published=published or detect_date(snippet),
            rank=rank,
        )

    @property
    def _own_domains(self) -> frozenset[str]:
        return frozenset({domain_of(self.url_for("x", 1))})


# --- concrete providers ------------------------------------------------------

class StartpageProvider(SearchProvider):
    id = "startpage"
    name = "Startpage"

    def url_for(self, query: str, limit: int) -> str:
        return f"https://www.startpage.com/sp/search?query={encode_query(query)}"

    def parse(self, html: str, page_url: str) -> list[SearchHit]:
        tree = parse_html(html)
        hits: list[SearchHit] = []
        for rank, block in enumerate(tree.find_all("div", cls="result"), start=1):
            anchor = block.find("a", cls="result-link") or block.find("a")
            if anchor is None:
                continue
            heading = anchor.find(("h2", "h3"))
            description = block.find("p", cls="description")
            hit = self._hit(
                anchor.get("href"),
                (heading.text() if heading else anchor.text()),
                description.text() if description else "",
                rank,
            )
            if hit is not None:
                hits.append(hit)
        return hits


class BraveProvider(SearchProvider):
    id = "brave"
    name = "Brave Search"

    def url_for(self, query: str, limit: int) -> str:
        return f"https://search.brave.com/search?q={encode_query(query)}"

    def parse(self, html: str, page_url: str) -> list[SearchHit]:
        tree = parse_html(html)
        hits: list[SearchHit] = []
        seen: set[str] = set()
        for rank, block in enumerate(tree.find_all("div", cls="snippet"), start=1):
            anchor = block.find("a", prefix={"href": "http"})
            if anchor is None:
                continue
            key = canonical_url(redirect_target(anchor.get("href")))
            if key in seen:
                continue
            title_node = (
                block.find("div", cls="title")
                or block.find(("h3", "h2"))
                or anchor
            )
            description = (
                block.find("div", cls="snippet-description")
                or block.find("div", cls="snippet-content")
            )
            hit = self._hit(
                anchor.get("href"),
                title_node.text(),
                description.text() if description else "",
                rank,
            )
            if hit is not None:
                seen.add(key)
                hits.append(hit)
        return hits


class BingProvider(SearchProvider):
    id = "bing"
    name = "Bing"
    supports_operators = False
    """Measured, not assumed: a `site:` query currently comes back with
    results from unrelated domains rather than with none, which is worse than
    a refusal because it looks like an answer."""

    def url_for(self, query: str, limit: int) -> str:
        return (
            f"https://www.bing.com/search?q={encode_query(query)}"
            f"&count={max(10, limit)}&setlang=en&cc=US"
        )

    def parse(self, html: str, page_url: str) -> list[SearchHit]:
        tree = parse_html(html)
        hits: list[SearchHit] = []
        for rank, block in enumerate(tree.find_all("li", cls="b_algo"), start=1):
            heading = block.find("h2")
            anchor = heading.find("a") if heading is not None else None
            if anchor is None:
                continue
            caption = block.find("div", cls="b_caption")
            paragraph = (caption or block).find("p")
            hit = self._hit(
                anchor.get("href"),
                heading.text(),
                paragraph.text() if paragraph else "",
                rank,
            )
            if hit is not None:
                hits.append(hit)
        return hits


class DuckDuckGoProvider(SearchProvider):
    id = "duckduckgo"
    name = "DuckDuckGo"

    def url_for(self, query: str, limit: int) -> str:
        return f"https://html.duckduckgo.com/html/?q={encode_query(query)}"

    def parse(self, html: str, page_url: str) -> list[SearchHit]:
        tree = parse_html(html)
        hits: list[SearchHit] = []
        for rank, block in enumerate(tree.find_all("div", cls="result"), start=1):
            anchor = block.find("a", cls="result__a")
            if anchor is None:
                continue
            snippet = block.find("a", cls="result__snippet") or block.find(
                "div", cls="result__snippet"
            )
            hit = self._hit(
                anchor.get("href"),
                anchor.text(),
                snippet.text() if snippet else "",
                rank,
            )
            if hit is not None:
                hits.append(hit)
        return hits


class GoogleProvider(SearchProvider):
    id = "google"
    name = "Google"

    def url_for(self, query: str, limit: int) -> str:
        return (
            f"https://www.google.com/search?q={encode_query(query)}"
            f"&num={max(10, limit)}&hl=en"
        )

    def parse(self, html: str, page_url: str) -> list[SearchHit]:
        tree = parse_html(html)
        hits: list[SearchHit] = []
        seen: set[str] = set()
        rank = 0
        for anchor in tree.find_all("a", prefix={"href": "http"}):
            heading = anchor.find("h3")
            if heading is None:
                continue
            key = canonical_url(anchor.get("href"))
            if key in seen:
                continue
            container = anchor.parent.parent if anchor.parent else None
            snippet_node = container.find("div", cls="VwiC3b") if container else None
            rank += 1
            hit = self._hit(
                anchor.get("href"),
                heading.text(),
                snippet_node.text() if snippet_node else "",
                rank,
            )
            if hit is not None:
                seen.add(key)
                hits.append(hit)
        return hits


class SearxProvider(SearchProvider):
    """A SearXNG instance — itself a meta-search over several engines.

    Included because it is the one provider in this list that is *designed* to
    be read by software, and because when the commercial endpoints are having
    a bad day it usually is not.
    """

    id = "searxng"
    name = "SearXNG"

    def __init__(self, base_url: str = "https://search.inetol.net") -> None:
        self.base_url = base_url.rstrip("/")

    def url_for(self, query: str, limit: int) -> str:
        return f"{self.base_url}/search?q={encode_query(query)}"

    def parse(self, html: str, page_url: str) -> list[SearchHit]:
        tree = parse_html(html)
        hits: list[SearchHit] = []
        blocks = tree.find_all("article", cls="result") or tree.find_all("div", cls="result")
        for rank, block in enumerate(blocks, start=1):
            heading = block.find(("h3", "h2"))
            anchor = heading.find("a") if heading is not None else block.find("a")
            if anchor is None:
                continue
            content = block.find("p", cls="content") or block.find("p")
            hit = self._hit(
                anchor.get("href"),
                (heading.text() if heading is not None else anchor.text()),
                content.text() if content else "",
                rank,
            )
            if hit is not None:
                hits.append(hit)
        return hits


class MojeekProvider(SearchProvider):
    id = "mojeek"
    name = "Mojeek"

    def url_for(self, query: str, limit: int) -> str:
        return f"https://www.mojeek.com/search?q={encode_query(query)}"

    def parse(self, html: str, page_url: str) -> list[SearchHit]:
        tree = parse_html(html)
        hits: list[SearchHit] = []
        for rank, block in enumerate(tree.find_all("li"), start=1):
            anchor = block.find("a", cls="title")
            if anchor is None:
                continue
            paragraph = block.find("p", cls="s") or block.find("p")
            hit = self._hit(
                anchor.get("href"),
                anchor.text(),
                paragraph.text() if paragraph else "",
                rank,
            )
            if hit is not None:
                hits.append(hit)
        return hits


PROVIDERS: dict[str, SearchProvider] = {
    provider.id: provider
    for provider in (
        StartpageProvider(),
        BraveProvider(),
        BingProvider(),
        DuckDuckGoProvider(),
        SearxProvider(),
        GoogleProvider(),
        MojeekProvider(),
    )
}

DEFAULT_ORDER: tuple[str, ...] = (
    "brave", "startpage", "bing", "duckduckgo", "searxng", "google", "mojeek",
)
"""Tried in this order. It is a preference, not a hierarchy of quality: it is
ordered by which endpoint most reliably answers an automated request without a
challenge page, measured rather than assumed, because that is the only
property that matters when the alternative is no results at all. Brave first
costs about five seconds less per search than the order this file shipped
with."""


# --- generic fallback --------------------------------------------------------

_NAVIGATION_WORDS = frozenset({
    "next", "previous", "prev", "more", "images", "videos", "news", "maps",
    "settings", "preferences", "privacy", "terms", "about", "help", "sign in",
    "log in", "feedback", "advanced search", "all results", "translate",
})


def parse_generic(
    html: str, page_url: str, provider_id: str, provider_name: str, limit: int = 20
) -> list[SearchHit]:
    """Read a result page nobody has a parser for.

    Outbound links with real anchor text, in document order, minus the
    provider's own navigation. It produces poorer titles and no snippets, and
    it keeps a search working through the reshuffle of a result page's markup
    — which happens far more often than a search endpoint disappearing.
    """
    tree = parse_html(html)
    own = domain_of(page_url)
    hits: list[SearchHit] = []
    seen: set[str] = set()
    for anchor in tree.find_all("a", prefix={"href": "http"}):
        href = redirect_target(anchor.get("href"))
        if not is_safe_url(href):
            continue
        domain = domain_of(href)
        if not domain or domain == own:
            continue
        key = canonical_url(href)
        if key in seen:
            continue
        title = collapse(anchor.text())
        if len(title) < 12 or title.lower() in _NAVIGATION_WORDS:
            continue
        seen.add(key)
        hits.append(SearchHit(
            url=href,
            title=truncate(title, 180),
            snippet="",
            domain=domain,
            source_id=provider_id,
            source_name=provider_name,
            source_kind=SourceKind.WEB,
            rank=len(hits) + 1,
        ))
        if len(hits) >= limit:
            break
    return hits


# --- the router --------------------------------------------------------------

class ProviderRouter:
    """Chooses a provider, falls back, and remembers what refused us.

    The cooldown is the whole reason this is a class rather than a function:
    within one deep search the same provider is asked for five site-restricted
    queries in a row, and walking into the same rate limit five times wastes
    ten seconds to learn what the first 429 already said.
    """

    def __init__(
        self,
        order: tuple[str, ...] | list[str] = DEFAULT_ORDER,
        providers: dict[str, SearchProvider] | None = None,
        cooldown_seconds: float = COOLDOWN_SECONDS,
    ) -> None:
        catalogue = providers if providers is not None else PROVIDERS
        self._providers = [catalogue[key] for key in order if key in catalogue]
        if not self._providers:
            self._providers = list(catalogue.values())
        self._cooldown = cooldown_seconds
        self._blocked_until: dict[str, float] = {}
        self.attempts: list[ProviderResponse] = []

    @property
    def provider_ids(self) -> list[str]:
        return [provider.id for provider in self._providers]

    def available(self, needs_operators: bool = False) -> list[SearchProvider]:
        now = time.monotonic()
        return [
            provider for provider in self._providers
            if self._blocked_until.get(provider.id, 0.0) <= now
            and (provider.supports_operators or not needs_operators)
        ]

    def search(
        self,
        query: str,
        fetcher: Fetcher,
        *,
        limit: int = 10,
        needs_operators: bool = False,
        expect_domain: str = "",
        max_providers: int = 3,
    ) -> ProviderResponse:
        """First provider that answers with usable rows wins.

        `expect_domain` is the site-restriction check: a provider that ignored
        the operator returns rows from everywhere, and rather than trusting the
        declaration, the rows themselves are filtered and a provider that
        produced none is treated as having failed this query.
        """
        attempted = 0
        last: ProviderResponse | None = None

        for provider in self.available(needs_operators):
            if attempted >= max_providers:
                break
            attempted += 1
            response = self._ask(provider, query, fetcher, limit, expect_domain)
            self.attempts.append(response)
            if response.ok:
                return response
            last = response

        if last is not None:
            return last
        return ProviderResponse(
            provider_id="",
            name="Web providers",
            state=SourceState.FAILED,
            detail="every provider is in cooldown after refusing an earlier request",
        )

    def note_blocked(self, provider_id: str) -> None:
        self._blocked_until[provider_id] = time.monotonic() + self._cooldown

    # --- internals -----------------------------------------------------------

    def _ask(
        self,
        provider: SearchProvider,
        query: str,
        fetcher: Fetcher,
        limit: int,
        expect_domain: str,
    ) -> ProviderResponse:
        url = provider.url_for(query, limit)
        started = time.monotonic()
        result: FetchResult = fetcher.fetch(url, wait_for_idle=True)
        elapsed = int((time.monotonic() - started) * 1000)

        if result.error:
            return ProviderResponse(
                provider.id, provider.name, state=SourceState.FAILED,
                detail=result.error, duration_ms=elapsed, url=url,
            )
        if result.blocked or looks_blocked(result.html, result.status):
            self.note_blocked(provider.id)
            return ProviderResponse(
                provider.id, provider.name, state=SourceState.BLOCKED,
                detail=f"refused the request (HTTP {result.status or '?'})",
                duration_ms=elapsed, url=url,
            )

        try:
            hits = provider.parse(result.html, result.final_url or url)
        except Exception:
            _log.exception("%s parser raised", provider.id)
            hits = []
        if not hits:
            hits = parse_generic(
                result.html, result.final_url or url, provider.id, provider.name, limit
            )

        if expect_domain:
            hits = [
                hit for hit in hits
                if hit.domain == expect_domain or hit.domain.endswith("." + expect_domain)
            ]
        hits = hits[:limit]
        for position, hit in enumerate(hits, start=1):
            hit.rank = position
            hit.query = query

        if not hits:
            return ProviderResponse(
                provider.id, provider.name, state=SourceState.EMPTY,
                detail="no usable rows on the result page",
                duration_ms=elapsed, url=url,
            )
        return ProviderResponse(
            provider.id, provider.name, hits=hits, state=SourceState.OK,
            duration_ms=elapsed, url=url,
        )

    def status(self) -> dict[str, Any]:
        now = time.monotonic()
        return {
            "providers": self.provider_ids,
            "cooling": [
                key for key, until in self._blocked_until.items() if until > now
            ],
            "attempts": [
                {
                    "provider": attempt.provider_id,
                    "state": attempt.state.value,
                    "hits": len(attempt.hits),
                    "durationMs": attempt.duration_ms,
                    "detail": attempt.detail,
                }
                for attempt in self.attempts
            ],
        }
