"""The research engine: one pipeline, two modes.

Web and Deep are not two engines. They run the same stages in the same order —
normalise, plan, collect, fetch, extract, score, rank — and differ in three
things: how many sources are asked, how many pages are opened, and whether the
ranked results are then grouped into findings. Keeping it one pipeline is what
makes "Deep Search is an advanced mode of Web Search" true in the code rather
than only in the interface.

    query
      -> normalizer            (deterministic, never rewrites intent)
      -> planner               (one query for Web, up to three for Deep)
      -> provider router       (Web) / five source adapters + providers (Deep)
      -> result collector      (canonical URLs, per-domain caps, bounded)
      -> headless guest browser
      -> extraction            (noise removed, bounded)
      -> information collector (passages, TF-IDF over what was collected)
      -> relevance scoring     (nine signals, explainable)
      -> grouping              (Deep only)
      -> SearchOutcome

Everything is bounded and everything is cancellable. The budget is checked
between stages and before every page fetch, so a search that runs out of time
returns what it has with the remaining sources marked skipped — a partial
result the user can read beats a spinner that eventually says "timed out".

No model is involved at any stage. Nothing in this package imports
`stc.intelligence`, and a test asserts it.
"""

from __future__ import annotations

import hashlib
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from stc.core.logging_setup import get_logger
from stc.research.adapters import DEEP_SOURCES, SourceAdapter
from stc.research.browser import CancelToken, Fetcher, FetchResult
from stc.research.cache import SearchCache
from stc.research.collector import CollectorLimits, ResultCollector
from stc.research.extraction import ExtractionLimits, extract_document
from stc.research.grouping import GroupingLimits, group_results
from stc.research.information import InformationCollectorEngine, InformationLimits
from stc.research.models import (
    PageDocument,
    ScoredResult,
    SearchHit,
    SearchMode,
    SearchOutcome,
    SearchProgress,
    SourceState,
    SourceStatus,
)
from stc.research.providers import DEFAULT_ORDER, ProviderRouter
from stc.research.queries import normalize_query, plan_for
from stc.research.ranking import RankingContext, RelevanceScorer, diversity_score

_log = get_logger("research.engine")

PAGE_READS_PER_DOMAIN = 2
"""How many pages one domain may contribute to a single search's reading."""

ProgressCallback = Callable[[SearchProgress], None]
FetcherFactory = Callable[[], Fetcher]


@dataclass(slots=True)
class SearchLimits:
    """Every ceiling one search may not cross.

    Sized for the baseline machine — an i5-6300U with 12 GB and Intel HD 520 —
    where the binding constraint is not memory but the two cores shared
    between Chromium, the UI thread and everything else. Three concurrent page
    loads is where a fourth stops making the search faster.
    """

    mode: SearchMode = SearchMode.WEB
    provider_results: int = 10
    per_source_results: int = 6
    max_results: int = 12
    max_per_domain: int = 2
    max_per_source: int = 8
    max_pages: int = 4
    """How many pages may be opened and read. The expensive half of a search."""

    page_concurrency: int = 2
    total_budget_seconds: float = 60.0
    navigation_timeout_ms: int = 15_000
    idle_timeout_ms: int = 3_000
    max_total_extract_chars: int = 60_000
    extraction: ExtractionLimits = field(default_factory=ExtractionLimits)
    information: InformationLimits = field(default_factory=InformationLimits)
    grouping: GroupingLimits = field(default_factory=GroupingLimits)

    @classmethod
    def web(cls) -> SearchLimits:
        return cls(
            mode=SearchMode.WEB,
            provider_results=12,
            max_results=12,
            max_per_domain=2,
            # One provider answers a web search, so a per-source cap below the
            # result limit would throw away rows for no reason -- it exists to
            # stop one *deep* source crowding out the other four.
            max_per_source=12,
            max_pages=4,
            page_concurrency=2,
            total_budget_seconds=60.0,
            navigation_timeout_ms=15_000,
            idle_timeout_ms=2_500,
            max_total_extract_chars=48_000,
            extraction=ExtractionLimits(max_chars=10_000, max_paragraphs=80),
            information=InformationLimits(passages_per_result=2),
        )

    @classmethod
    def deep(cls) -> SearchLimits:
        return cls(
            mode=SearchMode.DEEP,
            provider_results=8,
            per_source_results=6,
            max_results=28,
            max_per_domain=3,
            max_per_source=8,
            max_pages=10,
            page_concurrency=3,
            total_budget_seconds=150.0,
            navigation_timeout_ms=18_000,
            idle_timeout_ms=5_000,
            max_total_extract_chars=140_000,
            extraction=ExtractionLimits(max_chars=16_000, max_paragraphs=140),
            information=InformationLimits(passages_per_result=3),
            grouping=GroupingLimits(),
        )

    def collector_limits(self) -> CollectorLimits:
        return CollectorLimits(
            max_results=self.max_results,
            max_per_domain=self.max_per_domain,
            max_per_source=self.max_per_source,
        )


class _Budget:
    """The wall clock and the cancel flag, asked the same question."""

    def __init__(self, seconds: float, cancel: CancelToken) -> None:
        self._deadline = time.monotonic() + max(1.0, seconds)
        self._cancel = cancel
        self.expired = False

    @property
    def cancelled(self) -> bool:
        return self._cancel.cancelled

    @property
    def remaining(self) -> float:
        return max(0.0, self._deadline - time.monotonic())

    def spent(self) -> bool:
        if self._cancel.cancelled:
            return True
        if self.remaining <= 0.0:
            self.expired = True
            return True
        return False


class ResearchEngine:
    """Runs a search. Holds no Qt, no services, and no model."""

    def __init__(
        self,
        fetcher_factory: FetcherFactory,
        cache: SearchCache | None = None,
        lifecycle: Any = None,
        provider_order: tuple[str, ...] | list[str] = DEFAULT_ORDER,
        monitor: Any = None,
        close_fetcher: bool = False,
    ) -> None:
        self._fetcher_factory = fetcher_factory
        self._cache = cache
        self._lifecycle = lifecycle
        self._provider_order = tuple(provider_order)
        self._monitor = monitor
        self._close_fetcher = close_fetcher
        self._scorer = RelevanceScorer()

    # --- entry point ---------------------------------------------------------

    def search(
        self,
        query: str,
        mode: SearchMode = SearchMode.WEB,
        *,
        limits: SearchLimits | None = None,
        progress: ProgressCallback | None = None,
        cancel: CancelToken | None = None,
        fetcher: Fetcher | None = None,
        refresh: bool = False,
    ) -> SearchOutcome:
        """Run one search and return everything it produced.

        Never raises for an ordinary failure — no network, a blocked provider,
        a page that will not load. Those come back inside the outcome, because
        the page has to show them and an exception is not a result.
        """
        mode = SearchMode(mode)
        limits = limits or (SearchLimits.deep() if mode is SearchMode.DEEP else SearchLimits.web())
        cancel = cancel or CancelToken()
        budget = _Budget(limits.total_budget_seconds, cancel)
        started = time.monotonic()
        query_id = _query_id(query)

        outcome = SearchOutcome(mode=mode, query=query.strip())
        self._record("SEARCH_START", mode=mode.value, query=query_id, chars=len(query.strip()))
        self._record("SEARCH_MODE_SELECTED", mode=mode.value, query=query_id,
                     maxPages=limits.max_pages, budgetSeconds=int(limits.total_budget_seconds))

        normalized = normalize_query(query)
        if not normalized.valid:
            outcome.error = "Type at least two characters to search."
            self._record("SEARCH_FAILED", mode=mode.value, query=query_id, reason="too short")
            return outcome

        plan = plan_for(normalized, deep=mode is SearchMode.DEEP)
        outcome.normalized_query = normalized.text
        outcome.queries = plan.texts()
        self._record(
            "SEARCH_QUERY_NORMALIZED", mode=mode.value, query=query_id,
            terms=len(normalized.terms), variants=len(plan.variants),
            phrases=len(normalized.phrases),
        )

        ram_before = self._process_ram()
        router = ProviderRouter(self._provider_order)
        collector = ResultCollector(limits.collector_limits())
        owned_fetcher = fetcher is None
        active: Fetcher | None = fetcher

        try:
            if active is None:
                # The browser records its own BROWSER_STARTED/BROWSER_READY, so
                # that a search reusing an already-open one does not claim to
                # have started a browser it did not.
                active = self._fetcher_factory()

            if mode is SearchMode.DEEP:
                self._collect_deep(
                    plan, active, router, collector, outcome, limits, budget, progress, query_id
                )
            else:
                self._collect_web(
                    plan, active, router, collector, outcome, limits, budget, progress, query_id
                )

            self._record(
                "RESULTS_COLLECTED", mode=mode.value, query=query_id,
                collected=len(collector), **{
                    key: value for key, value in collector.summary().items()
                    if key in ("offered", "duplicateUrl", "duplicateTitle", "domainCapped")
                },
            )

            results = self._read_pages(
                collector.hits, active, limits, budget, progress, mode, query_id, refresh
            )
            results = self._rank(results, plan, limits, progress, mode, query_id)

            if mode is SearchMode.DEEP and results:
                self._emit(progress, "grouping", "Grouping findings…", mode)
                information = InformationCollectorEngine(limits.information)
                information.prepare(normalized.text, results)
                outcome.findings = group_results(results, information, limits.grouping)
                self._record(
                    "FINDINGS_GROUPED", mode=mode.value, query=query_id,
                    findings=len(outcome.findings), results=len(results),
                )

            outcome.results = results
        except Exception as exc:  # pragma: no cover - defensive
            _log.exception("Search failed")
            outcome.error = "The search could not be completed."
            self._record(
                "SEARCH_FAILED", mode=mode.value, query=query_id,
                reason=f"{type(exc).__name__}: {exc}"[:120],
            )
        finally:
            if owned_fetcher and self._close_fetcher and active is not None:
                closer = getattr(active, "close", None)
                if callable(closer):
                    closer()
            if self._cache is not None:
                self._cache.flush()

        outcome.cancelled = cancel.cancelled
        duration_ms = int((time.monotonic() - started) * 1000)
        ram_after = self._process_ram()
        outcome.stats = {
            "durationMs": duration_ms,
            "collected": collector.summary(),
            "providers": router.status(),
            "pagesFetched": sum(1 for result in outcome.results if result.extracted),
            "extractedChars": sum(
                result.document.char_count for result in outcome.results
                if result.document is not None
            ),
            "diversity": round(diversity_score(outcome.results), 3),
            "ramBeforeMb": ram_before,
            "ramAfterMb": ram_after,
            "budgetExpired": budget.expired,
            "cache": self._cache.status() if self._cache is not None else {},
        }

        if budget.expired and not outcome.results:
            outcome.error = outcome.error or "The search ran out of time before it found anything."
            self._record("SEARCH_TIMEOUT", mode=mode.value, query=query_id, durationMs=duration_ms)
        elif budget.expired:
            self._record("SEARCH_TIMEOUT", mode=mode.value, query=query_id,
                         durationMs=duration_ms, partial=True)

        if cancel.cancelled:
            self._emit(progress, "cancelled", "Search cancelled.", mode)
        else:
            self._emit(progress, "complete", "Complete", mode)

        self._record(
            "SEARCH_COMPLETE", mode=mode.value, query=query_id, durationMs=duration_ms,
            results=len(outcome.results), findings=len(outcome.findings),
            sources=len([s for s in outcome.sources if s.ok]),
            failedSources=len([s for s in outcome.sources if not s.ok]),
            partial=outcome.partial, cancelled=outcome.cancelled,
            ramMb=ram_after,
        )
        return outcome

    # --- collection ----------------------------------------------------------

    def _collect_web(
        self,
        plan: Any,
        fetcher: Fetcher,
        router: ProviderRouter,
        collector: ResultCollector,
        outcome: SearchOutcome,
        limits: SearchLimits,
        budget: _Budget,
        progress: ProgressCallback | None,
        query_id: str,
    ) -> None:
        """One query, one provider, with fallback. The fast path."""
        self._emit(progress, "searching", "Searching…", SearchMode.WEB)
        query = plan.primary

        cached = self._cached_hits(query, "web")
        if cached is not None:
            collector.add_all(cached)
            outcome.sources.append(SourceStatus(
                source_id="cache", name="Recent results", state=SourceState.OK,
                results=len(cached), detail="from this session's cache", query=query,
            ))
            return

        response = router.search(
            query, fetcher, limit=limits.provider_results, max_providers=3
        )
        if response.provider_id:
            self._record(
                "SEARCH_PROVIDER_SELECTED", mode="web", query=query_id,
                provider=response.provider_id, state=response.state.value,
                results=len(response.hits), durationMs=response.duration_ms,
            )
        for attempt in router.attempts:
            outcome.sources.append(SourceStatus(
                source_id=attempt.provider_id or "providers",
                name=attempt.name,
                state=attempt.state,
                results=len(attempt.hits),
                duration_ms=attempt.duration_ms,
                detail=attempt.detail,
                query=query,
            ))

        self._emit(progress, "collecting", "Collecting results…", SearchMode.WEB)
        collector.add_all(response.hits)
        if response.hits:
            self._store_hits(query, "web", response.hits)

    def _collect_deep(
        self,
        plan: Any,
        fetcher: Fetcher,
        router: ProviderRouter,
        collector: ResultCollector,
        outcome: SearchOutcome,
        limits: SearchLimits,
        budget: _Budget,
        progress: ProgressCallback | None,
        query_id: str,
    ) -> None:
        """Five named sources, then the open web, each reported separately."""
        self._emit(progress, "starting", "Starting Deep Search…", SearchMode.DEEP)

        for adapter in DEEP_SOURCES:
            if budget.spent():
                outcome.sources.append(SourceStatus(
                    source_id=adapter.id, name=adapter.name, state=SourceState.SKIPPED,
                    detail="the search ran out of time before reaching this source",
                ))
                continue

            self._emit(progress, f"source:{adapter.id}", f"Searching {adapter.name}…",
                       SearchMode.DEEP)
            self._record("DEEP_SOURCE_STARTED", mode="deep", query=query_id, source=adapter.id)
            status, hits = self._ask_source(adapter, plan, fetcher, router, limits)
            outcome.sources.append(status)
            collector.add_all(hits)

        if not budget.spent() and not collector.full:
            self._emit(progress, "source:web", "Searching the web…", SearchMode.DEEP)
            for variant in plan.variants[:2]:
                if budget.spent() or collector.full:
                    break
                response = router.search(
                    variant.text, fetcher, limit=limits.provider_results, max_providers=2
                )
                if response.provider_id:
                    self._record(
                        "SEARCH_PROVIDER_SELECTED", mode="deep", query=query_id,
                        provider=response.provider_id, state=response.state.value,
                        results=len(response.hits), variant=variant.purpose,
                    )
                outcome.sources.append(SourceStatus(
                    source_id=response.provider_id or "providers",
                    name=response.name or "Web",
                    state=response.state,
                    results=len(response.hits),
                    duration_ms=response.duration_ms,
                    detail=response.detail,
                    query=variant.text,
                ))
                collector.add_all(response.hits)

        self._emit(progress, "collecting", "Collecting pages…", SearchMode.DEEP)

    def _ask_source(
        self,
        adapter: SourceAdapter,
        plan: Any,
        fetcher: Fetcher,
        router: ProviderRouter,
        limits: SearchLimits,
    ) -> tuple[SourceStatus, list[SearchHit]]:
        """One source, isolated. A source that raises fails alone."""
        query = adapter.query_for(plan)
        cached = self._cached_hits(query, adapter.id)
        if cached is not None:
            return (
                SourceStatus(
                    source_id=adapter.id, name=adapter.name, state=SourceState.OK,
                    results=len(cached), detail="from this session's cache", query=query,
                ),
                cached,
            )
        try:
            result = adapter.search(plan, fetcher, router, limit=limits.per_source_results)
        except Exception as exc:  # pragma: no cover - the adapter guards itself too
            _log.exception("Source %s failed", adapter.id)
            return (
                SourceStatus(
                    source_id=adapter.id, name=adapter.name, state=SourceState.FAILED,
                    detail=f"{type(exc).__name__}"[:80], query=query,
                ),
                [],
            )
        if result.hits:
            self._store_hits(query, adapter.id, result.hits)
        return result.status, result.hits

    # --- reading -------------------------------------------------------------

    def _read_pages(
        self,
        hits: list[SearchHit],
        fetcher: Fetcher,
        limits: SearchLimits,
        budget: _Budget,
        progress: ProgressCallback | None,
        mode: SearchMode,
        query_id: str,
        refresh: bool,
    ) -> list[ScoredResult]:
        """Open the most promising pages and read them.

        Which pages: the ones whose source did not already hand over its
        content. Stack Exchange and GitHub answer with the body of the
        question or the issue, so opening those pages would spend the budget
        re-reading text already in hand — and both refuse an automated request
        anyway.
        """
        results = [ScoredResult(hit=hit) for hit in hits]
        if not results:
            return results

        self._emit(progress, "extracting", "Extracting information…", mode)
        # Two reads per domain at most. Measured: a deep search spent three of
        # its ten page slots on three Wikipedia articles, which is the same
        # source answering three times while a page from somewhere else went
        # unread. The collector caps *results* per domain; this caps the far
        # more expensive thing, which is fetches.
        per_domain: Counter[str] = Counter()
        candidates: list[ScoredResult] = []
        for result in results:
            if len(candidates) >= limits.max_pages:
                break
            if not self._should_read(result.hit):
                continue
            domain = result.hit.domain
            if per_domain[domain] >= PAGE_READS_PER_DOMAIN:
                continue
            per_domain[domain] += 1
            candidates.append(result)

        pending: list[ScoredResult] = []
        for result in candidates:
            cached = None if refresh else self._cached_document(result.hit.url)
            if cached is not None:
                result.document = cached
                continue
            pending.append(result)

        extracted_chars = sum(
            result.document.char_count for result in results if result.document is not None
        )

        batch: list[ScoredResult] = []
        for result in pending:
            if budget.spent():
                result.note = "not read: the search ran out of time"
                continue
            batch.append(result)

        for start in range(0, len(batch), max(1, limits.page_concurrency)):
            if budget.spent():
                break
            window = batch[start:start + max(1, limits.page_concurrency)]
            fetches = fetcher.fetch_many(
                [result.hit.url for result in window], wait_for_idle=True
            )
            for result, fetch in zip(window, fetches, strict=False):
                self._record(
                    "PAGE_FETCHED", mode=mode.value, query=query_id,
                    domain=result.hit.domain, status=fetch.status,
                    bytes=fetch.bytes, durationMs=fetch.duration_ms,
                    ok=fetch.ok, reason=fetch.error or None,
                )
                document = self._document_from(fetch, result, limits)
                result.document = document
                if document.ok:
                    extracted_chars += document.char_count
                    self._store_document(result.hit.url, document)
                    self._record(
                        "CONTENT_EXTRACTED", mode=mode.value, query=query_id,
                        domain=result.hit.domain, chars=document.char_count,
                        paragraphs=len(document.paragraphs), durationMs=document.extract_ms,
                    )
                if extracted_chars >= limits.max_total_extract_chars:
                    break
            if extracted_chars >= limits.max_total_extract_chars:
                break

        return results

    @staticmethod
    def _should_read(hit: SearchHit) -> bool:
        """Is opening this page worth a fetch?

        A source that already returned its content through its own interface
        is not read again — the passage would be identical and the page is
        behind a bot check.
        """
        if hit.source_id in ("stackoverflow", "superuser", "github"):
            return False
        return True

    def _document_from(
        self, fetch: FetchResult, result: ScoredResult, limits: SearchLimits
    ) -> PageDocument:
        """Extract, and classify what happened when there is nothing to extract."""
        document = extract_document(
            fetch.html,
            result.hit.url,
            status=fetch.status,
            final_url=fetch.final_url,
            fetch_ms=fetch.duration_ms,
            limits=limits.extraction,
        )
        if document.ok and not fetch.blocked and fetch.status not in (401, 403, 429):
            return document

        if fetch.blocked or fetch.status in (401, 403, 429):
            # A challenge page extracts perfectly well, and what it yields is
            # the wording of the refusal. Left as content it becomes a passage,
            # a finding and a citation -- all of them describing a bot check
            # rather than the subject. So a refusal is a refusal whatever text
            # came with it.
            document.ok = False
            document.paragraphs = []
            result.state = SourceState.BLOCKED
            result.note = "the site refused an automated request"
            document.failure = result.note
            return document

        if fetch.error:
            result.state = SourceState.FAILED
            result.note = "the page could not be opened"
        else:
            result.state = SourceState.EMPTY
            result.note = "no readable text on the page"
        document.failure = document.failure or result.note
        return document

    # --- ranking -------------------------------------------------------------

    def _rank(
        self,
        results: list[ScoredResult],
        plan: Any,
        limits: SearchLimits,
        progress: ProgressCallback | None,
        mode: SearchMode,
        query_id: str,
    ) -> list[ScoredResult]:
        if not results:
            return results
        self._emit(progress, "ranking", "Ranking results…", mode)

        information = InformationCollectorEngine(limits.information)
        information.prepare(plan.normalized.text, results)
        for result in results:
            result.passages = information.passages(result)

        context = RankingContext(query=plan.normalized, engine=information)
        ranked = self._scorer.rank(results, context)
        deduplicated = information.drop_duplicate_content(ranked)
        removed = len(ranked) - len(deduplicated)

        self._record(
            "RESULT_SCORED", mode=mode.value, query=query_id, scored=len(ranked),
            duplicatesDropped=removed,
            top=round(deduplicated[0].score, 3) if deduplicated else 0.0,
        )
        return deduplicated[: limits.max_results]

    # --- cache ---------------------------------------------------------------

    def _cached_hits(self, query: str, source: str) -> list[SearchHit] | None:
        if self._cache is None:
            return None
        payload = self._cache.get(self._cache.serp_key(query, source))
        if not payload:
            return None
        try:
            return [_hit_from_dict(row) for row in payload]
        except Exception:  # pragma: no cover - a corrupt entry is a miss
            return None

    def _store_hits(self, query: str, source: str, hits: list[SearchHit]) -> None:
        if self._cache is None:
            return
        self._cache.put(
            self._cache.serp_key(query, source), [hit.to_dict() for hit in hits]
        )

    def _cached_document(self, url: str) -> PageDocument | None:
        if self._cache is None:
            return None
        payload = self._cache.get_page(url)
        if not isinstance(payload, dict):
            return None
        document = PageDocument(
            url=payload.get("url", url),
            final_url=payload.get("finalUrl", url),
            status=int(payload.get("status", 0) or 0),
            title=payload.get("title", ""),
            headings=list(payload.get("headings", [])),
            paragraphs=list(payload.get("paragraphs", [])),
            published=payload.get("published", ""),
            html_bytes=int(payload.get("htmlBytes", 0) or 0),
            ok=bool(payload.get("ok")),
        )
        return document if document.ok else None

    def _store_document(self, url: str, document: PageDocument) -> None:
        if self._cache is None:
            return
        payload = document.to_dict()
        payload["paragraphs"] = document.paragraphs
        self._cache.put_page(url, payload)

    # --- plumbing ------------------------------------------------------------

    def _emit(
        self, progress: ProgressCallback | None, stage: str, message: str, mode: SearchMode
    ) -> None:
        if progress is None:
            return
        try:
            progress(SearchProgress(stage=stage, message=message, mode=mode))
        except Exception:  # pragma: no cover - a listener must not break a search
            _log.debug("Progress listener failed", exc_info=True)

    def _record(self, event: str, **fields: Any) -> None:
        """Write one lifecycle line.

        The query is a hash, never the text. A search history in a log file
        the user might send to somebody is exactly the kind of accident this
        application is built to not have.
        """
        if self._lifecycle is None:
            return
        try:
            self._lifecycle.record(event, **fields)
        except Exception:  # pragma: no cover
            _log.debug("Lifecycle record failed", exc_info=True)

    def _process_ram(self) -> float:
        if self._monitor is None:
            return 0.0
        try:
            snapshot = self._monitor.sample(force=True)
            return round(float(snapshot.process_ram_mb), 1)
        except Exception:  # pragma: no cover
            return 0.0


def _query_id(query: str) -> str:
    """A stable, short, non-reversible identifier for one query."""
    digest = hashlib.sha256(query.strip().lower().encode("utf-8")).hexdigest()
    return digest[:10]


def _hit_from_dict(row: dict[str, Any]) -> SearchHit:
    from stc.research.models import SourceKind

    return SearchHit(
        url=row["url"],
        title=row.get("title", ""),
        snippet=row.get("snippet", ""),
        domain=row.get("domain", ""),
        source_id=row.get("sourceId", ""),
        source_name=row.get("sourceName", ""),
        source_kind=SourceKind(row.get("sourceKind", "web")),
        published=row.get("published", ""),
        rank=int(row.get("rank", 0) or 0),
        query=row.get("query", ""),
    )
