"""The value types the research subsystem passes around.

Everything here is a plain dataclass with a `to_dict()`, for the same reason
the rest of STC works that way: the layers above must be able to read a search
result without importing the engine, and QML can only read dicts, lists and
primitives.

Two rules are encoded in these types rather than in prose:

* **A result always knows where it came from.** `url`, `domain`, `title` and
  `source_name` are not optional decoration — they are the whole product. A
  finding that cannot name its sources is not a finding, so `Finding` holds
  the actual `ScoredResult` objects that support it rather than a summary of
  them.
* **A source that failed says so.** `SourceStatus` is emitted for every source
  that was *attempted*, with the reason when it did not work. Nothing in this
  package is allowed to report a source as searched because it was on the
  list.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class SearchMode(str, Enum):
    """The two modes of the one Search page."""

    WEB = "web"
    """Fast, provider-led, few pages. The default."""

    DEEP = "deep"
    """Multi-source, more pages, grouped findings. An advanced mode of the
    same page and the same pipeline stages, not a separate product."""


class SourceKind(str, Enum):
    """What kind of place a result came from.

    Used by the ranker (a troubleshooting query is better served by a
    discussion than by a reference page) and by the diversity measure, which
    is about *kinds* of evidence rather than about hostnames.
    """

    WEB = "web"
    DISCUSSION = "discussion"
    TECHNICAL_QA = "technical_qa"
    ISSUE_TRACKER = "issue_tracker"
    REFERENCE = "reference"


class SourceState(str, Enum):
    """The honest outcome of one source or provider."""

    OK = "ok"
    EMPTY = "empty"
    """It answered, and had nothing for this query. Not a failure."""

    FAILED = "failed"
    BLOCKED = "blocked"
    """It answered with a refusal — 403, a challenge page, a rate limit."""

    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    SKIPPED = "skipped"
    """Never attempted: the budget ran out, or the mode does not use it."""


class PassageKind(str, Enum):
    INFO = "info"
    PROBLEM = "problem"
    SOLUTION = "solution"


@dataclass(slots=True)
class SearchHit:
    """One row as a provider or an adapter reported it, before any fetching."""

    url: str
    title: str
    snippet: str = ""
    domain: str = ""
    source_id: str = ""
    """"brave", "reddit", "wikipedia" — the adapter or provider that found it."""

    source_name: str = ""
    source_kind: SourceKind = SourceKind.WEB
    published: str = ""
    """Only ever a date the source actually stated. Never inferred."""

    rank: int = 0
    query: str = ""
    """The exact query text that produced this row, so a result set built from
    several deterministic variations remains explainable."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "snippet": self.snippet,
            "domain": self.domain,
            "sourceId": self.source_id,
            "sourceName": self.source_name,
            "sourceKind": self.source_kind.value,
            "published": self.published,
            "rank": self.rank,
            "query": self.query,
        }


@dataclass(slots=True)
class PageDocument:
    """What was actually read off a page, after the noise was removed."""

    url: str
    final_url: str = ""
    status: int = 0
    title: str = ""
    headings: list[str] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    links: list[dict[str, str]] = field(default_factory=list)
    published: str = ""
    html_bytes: int = 0
    fetch_ms: int = 0
    extract_ms: int = 0
    ok: bool = False
    failure: str = ""

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)

    @property
    def char_count(self) -> int:
        return sum(len(p) for p in self.paragraphs)

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "finalUrl": self.final_url or self.url,
            "status": self.status,
            "title": self.title,
            "headings": list(self.headings),
            "published": self.published,
            "htmlBytes": self.html_bytes,
            "chars": self.char_count,
            "fetchMs": self.fetch_ms,
            "extractMs": self.extract_ms,
            "ok": self.ok,
            "failure": self.failure,
        }


@dataclass(slots=True)
class Passage:
    """A span of text taken verbatim from a page, with why it was kept."""

    text: str
    score: float = 0.0
    heading: str = ""
    kind: PassageKind = PassageKind.INFO

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "score": round(self.score, 3),
            "heading": self.heading,
            "kind": self.kind.value,
        }


@dataclass(slots=True)
class ScoredResult:
    """A hit, whatever was read from it, and the arithmetic behind its score."""

    hit: SearchHit
    document: PageDocument | None = None
    passages: list[Passage] = field(default_factory=list)
    score: float = 0.0
    signals: dict[str, float] = field(default_factory=dict)
    penalties: list[str] = field(default_factory=list)
    """Which discounts were applied, by name. Shown next to the score so a
    result that ranks low can say why rather than merely being low."""

    state: SourceState = SourceState.OK
    note: str = ""
    """Why this result is in the state it is, in the user's language."""

    @property
    def url(self) -> str:
        return self.hit.url

    @property
    def extracted(self) -> bool:
        return self.document is not None and self.document.ok

    @property
    def best_passage(self) -> str:
        return self.passages[0].text if self.passages else self.hit.snippet

    def to_dict(self) -> dict[str, Any]:
        payload = self.hit.to_dict()
        payload.update({
            "relevance": round(min(100.0, max(0.0, self.score * 100)), 1),
            "score": round(self.score, 4),
            "signals": {key: round(value, 4) for key, value in self.signals.items()},
            "penaltiesApplied": list(self.penalties),
            "passages": [passage.to_dict() for passage in self.passages],
            "passage": self.best_passage,
            "extracted": self.extracted,
            "extractedChars": self.document.char_count if self.document else 0,
            "state": self.state.value,
            "note": self.note,
            "document": self.document.to_dict() if self.document else None,
        })
        return payload


@dataclass(slots=True)
class Finding:
    """A cluster of results that are about the same thing.

    `statement` is a passage copied out of `supports[0]`, never a sentence
    this application wrote. `agreement` is a count of distinct sources, and the
    UI is expected to say "3 sources" rather than "consensus" unless the
    number earns it.
    """

    key: str
    label: str
    statement: str = ""
    keywords: list[str] = field(default_factory=list)
    supports: list[ScoredResult] = field(default_factory=list)
    score: float = 0.0

    @property
    def source_names(self) -> list[str]:
        seen: list[str] = []
        for result in self.supports:
            name = result.hit.source_name or result.hit.domain
            if name and name not in seen:
                seen.append(name)
        return seen

    @property
    def diversity(self) -> int:
        return len({result.hit.source_kind for result in self.supports})

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "statement": self.statement,
            "keywords": list(self.keywords),
            "score": round(self.score, 4),
            "relevance": round(min(100.0, max(0.0, self.score * 100)), 1),
            "sourceNames": self.source_names,
            "sourceCount": len(self.supports),
            "distinctSources": len(self.source_names),
            "diversity": self.diversity,
            "supports": [result.to_dict() for result in self.supports],
        }


@dataclass(slots=True)
class SourceStatus:
    """One line of the source-transparency table."""

    source_id: str
    name: str
    state: SourceState = SourceState.SKIPPED
    results: int = 0
    pages: int = 0
    duration_ms: int = 0
    detail: str = ""
    query: str = ""

    @property
    def ok(self) -> bool:
        return self.state in (SourceState.OK, SourceState.EMPTY)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sourceId": self.source_id,
            "name": self.name,
            "state": self.state.value,
            "ok": self.ok,
            "results": self.results,
            "pages": self.pages,
            "durationMs": self.duration_ms,
            "detail": self.detail,
            "query": self.query,
        }


@dataclass(slots=True)
class SearchOutcome:
    """Everything one search produced, successful parts included."""

    mode: SearchMode
    query: str
    normalized_query: str = ""
    queries: list[str] = field(default_factory=list)
    results: list[ScoredResult] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    sources: list[SourceStatus] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    cancelled: bool = False
    error: str = ""

    @property
    def partial(self) -> bool:
        """True when something worked and something did not.

        The distinction the UI needs: a partial result is shown with a warning,
        an empty one with an explanation, and there is no third case.
        """
        attempted = [status for status in self.sources if status.state is not SourceState.SKIPPED]
        failed = [status for status in attempted if not status.ok]
        return bool(self.results or self.findings) and bool(failed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode.value,
            "query": self.query,
            "normalizedQuery": self.normalized_query,
            "queries": list(self.queries),
            "results": [result.to_dict() for result in self.results],
            "findings": [finding.to_dict() for finding in self.findings],
            "sources": [status.to_dict() for status in self.sources],
            "stats": dict(self.stats),
            "resultCount": len(self.results),
            "findingCount": len(self.findings),
            "partial": self.partial,
            "cancelled": self.cancelled,
            "error": self.error,
            "ok": bool(self.results or self.findings) and not self.error,
        }


@dataclass(slots=True)
class SearchProgress:
    """One status line, as the page shows it while a search is running."""

    stage: str
    message: str
    step: int = 0
    total: int = 0
    mode: SearchMode = SearchMode.WEB

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "message": self.message,
            "step": self.step,
            "total": self.total,
            "mode": self.mode.value,
        }
