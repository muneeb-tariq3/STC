"""STC's local research subsystem — Web Search and Deep Search.

A self-contained search engine: query normalisation, a provider-independent
web search, five isolated deep sources, a headless guest browser, content
extraction, deterministic ranking and cross-source grouping. It sits below the
service layer, holds no Qt and no database handle, and imports nothing from
`stc.intelligence` — there is no model anywhere in this package, by design and
by test.
"""

from stc.research.browser import (
    BrowserOptions,
    BrowserUnavailable,
    CancelToken,
    Fetcher,
    HeadlessBrowser,
    StaticFetcher,
)
from stc.research.cache import CacheLimits, SearchCache
from stc.research.engine import ResearchEngine, SearchLimits
from stc.research.models import (
    Finding,
    PageDocument,
    Passage,
    ScoredResult,
    SearchHit,
    SearchMode,
    SearchOutcome,
    SearchProgress,
    SourceKind,
    SourceState,
    SourceStatus,
)
from stc.research.queries import normalize_query, plan_deep, plan_web

__all__ = [
    "BrowserOptions",
    "BrowserUnavailable",
    "CacheLimits",
    "CancelToken",
    "Fetcher",
    "Finding",
    "HeadlessBrowser",
    "PageDocument",
    "Passage",
    "ResearchEngine",
    "ScoredResult",
    "SearchCache",
    "SearchHit",
    "SearchLimits",
    "SearchMode",
    "SearchOutcome",
    "SearchProgress",
    "SourceKind",
    "SourceState",
    "SourceStatus",
    "StaticFetcher",
    "normalize_query",
    "plan_deep",
    "plan_web",
]
