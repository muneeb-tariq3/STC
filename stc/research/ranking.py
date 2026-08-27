"""Deterministic, explainable relevance scoring.

Every result carries the arithmetic that produced its score, and the UI can
show it. That is not a debugging convenience: a local search engine with no
model behind it earns trust by being inspectable, and a number nobody can
account for is indistinguishable from a number that was made up.

Nine signals, each in [0, 1], combined by fixed weights and then reduced by
penalties. The weights are the product's opinion about what makes a result
useful, written down in one place instead of spread across the pipeline:

    query coverage      0.22   how much of what was asked appears at all
    content relevance   0.18   TF-IDF similarity to the query over the page
    title match         0.14   the title is the page's claim about itself
    phrase match        0.12   the words together, not merely present
    heading match       0.08   answered under a heading that asked it
    source usefulness   0.10   a troubleshooting query wants a discussion
    content quality     0.08   was there anything to read
    freshness           0.05   recent, mildly
    position prior      0.03   the provider's own ordering, barely

The last is deliberately near-zero. "First result equals best result" is the
assumption this module exists to avoid: the provider ranked for its own users
and its own advertisers, and a result set assembled from five sources has no
single meaningful original order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from stc.research.information import InformationCollectorEngine
from stc.research.models import ScoredResult, SourceKind, SourceState
from stc.research.queries import NormalizedQuery
from stc.research.textkit import coverage, freshness, phrase_hits

# How well a kind of source suits a kind of question. Not a quality ranking:
# Wikipedia is not worse than Reddit, it is worse at "why does my laptop fan
# run at 100% after the last update" and better at "what is a mutex".
SOURCE_FIT: dict[tuple[str, SourceKind], float] = {
    ("problem", SourceKind.DISCUSSION): 1.0,
    ("problem", SourceKind.TECHNICAL_QA): 1.0,
    ("problem", SourceKind.ISSUE_TRACKER): 0.9,
    ("problem", SourceKind.WEB): 0.6,
    ("problem", SourceKind.REFERENCE): 0.35,
    ("reference", SourceKind.REFERENCE): 1.0,
    ("reference", SourceKind.WEB): 0.7,
    ("reference", SourceKind.TECHNICAL_QA): 0.55,
    ("reference", SourceKind.DISCUSSION): 0.45,
    ("reference", SourceKind.ISSUE_TRACKER): 0.35,
    ("general", SourceKind.WEB): 0.75,
    ("general", SourceKind.REFERENCE): 0.75,
    ("general", SourceKind.TECHNICAL_QA): 0.7,
    ("general", SourceKind.DISCUSSION): 0.65,
    ("general", SourceKind.ISSUE_TRACKER): 0.55,
}


@dataclass(slots=True)
class ScoringWeights:
    query_coverage: float = 0.22
    content_relevance: float = 0.18
    title_match: float = 0.14
    phrase_match: float = 0.12
    source_fit: float = 0.10
    heading_match: float = 0.08
    content_quality: float = 0.08
    freshness: float = 0.05
    position_prior: float = 0.03

    def total(self) -> float:
        return (
            self.query_coverage + self.content_relevance + self.title_match
            + self.phrase_match + self.source_fit + self.heading_match
            + self.content_quality + self.freshness + self.position_prior
        )


@dataclass(slots=True)
class ScoringPenalties:
    not_extracted: float = 0.18
    """The page could not be read. The snippet may still be useful, so this is
    a discount rather than a rejection."""

    blocked: float = 0.10
    thin_content: float = 0.08
    duplicate: float = 0.25
    off_query: float = 0.35
    """Nothing of the query appears anywhere in the result. Almost always a
    provider that ignored an operator or served an unrelated page."""


@dataclass(slots=True)
class RankingContext:
    """What the scorer needs beyond the result itself."""

    query: NormalizedQuery
    engine: InformationCollectorEngine
    today: str = field(default_factory=lambda: date.today().isoformat())

    @property
    def intent(self) -> str:
        if self.query.looks_like_problem:
            return "problem"
        if self.query.looks_like_reference:
            return "reference"
        return "general"


class RelevanceScorer:
    """Scores one result at a time, and records why."""

    def __init__(
        self,
        weights: ScoringWeights | None = None,
        penalties: ScoringPenalties | None = None,
    ) -> None:
        self._weights = weights or ScoringWeights()
        self._penalties = penalties or ScoringPenalties()

    def score(self, result: ScoredResult, context: RankingContext) -> ScoredResult:
        """Fill in `score` and `signals`. Returns the same object."""
        weights = self._weights
        penalties = self._penalties
        hit = result.hit
        document = result.document
        terms = context.query.terms
        query_text = context.query.text

        body = " ".join(passage.text for passage in result.passages) or hit.snippet
        readable = " ".join(filter(None, [hit.title, body]))
        headings = " ".join(document.headings) if document is not None else ""

        signals: dict[str, float] = {
            "queryCoverage": coverage(terms, readable),
            "contentRelevance": context.engine.query_similarity(body) if body else 0.0,
            "titleMatch": coverage(terms, hit.title),
            "phraseMatch": min(1.0, phrase_hits(readable, query_text) / 2.0),
            "headingMatch": coverage(terms, headings) if headings else 0.0,
            "sourceFit": SOURCE_FIT.get((context.intent, hit.source_kind), 0.6),
            "contentQuality": self._quality(result),
            "freshness": freshness(hit.published, context.today),
            "positionPrior": self._position(hit.rank),
        }

        raw = (
            signals["queryCoverage"] * weights.query_coverage
            + signals["contentRelevance"] * weights.content_relevance
            + signals["titleMatch"] * weights.title_match
            + signals["phraseMatch"] * weights.phrase_match
            + signals["headingMatch"] * weights.heading_match
            + signals["sourceFit"] * weights.source_fit
            + signals["contentQuality"] * weights.content_quality
            + signals["freshness"] * weights.freshness
            + signals["positionPrior"] * weights.position_prior
        ) / max(0.0001, weights.total())

        applied: list[str] = []
        if not result.extracted:
            raw *= 1.0 - penalties.not_extracted
            applied.append("notExtracted")
        if result.state is SourceState.BLOCKED:
            raw *= 1.0 - penalties.blocked
            applied.append("blocked")
        if document is not None and document.ok and document.char_count < 400:
            raw *= 1.0 - penalties.thin_content
            applied.append("thinContent")
        if signals["queryCoverage"] <= 0.0 and signals["titleMatch"] <= 0.0:
            raw *= 1.0 - penalties.off_query
            applied.append("offQuery")

        signals["penalties"] = float(len(applied))
        result.signals = signals
        result.penalties = applied
        result.score = max(0.0, min(1.0, raw))
        return result

    def rank(
        self, results: list[ScoredResult], context: RankingContext
    ) -> list[ScoredResult]:
        """Score everything, then order by score.

        Ties break on whether the page was actually read and then on the
        provider's position — in that order, because a result STC has read is
        one it can show a passage for, and a passage is the point.
        """
        for result in results:
            self.score(result, context)
        return sorted(
            results,
            key=lambda item: (item.score, item.extracted, -item.hit.rank),
            reverse=True,
        )

    # --- signal helpers ------------------------------------------------------

    @staticmethod
    def _quality(result: ScoredResult) -> float:
        """Is there enough text here to be worth someone's time?

        Saturating rather than linear: 4000 characters of real content is not
        twice as useful as 2000, and rewarding length linearly is how a ranker
        learns to prefer the longest page rather than the best one.
        """
        document = result.document
        if document is None or not document.ok:
            return 0.15 if result.hit.snippet else 0.0
        chars = document.char_count
        if chars >= 4000:
            return 1.0
        if chars <= 200:
            return 0.15
        return 0.15 + (chars - 200) / 3800 * 0.85

    @staticmethod
    def _position(rank: int) -> float:
        if rank <= 0:
            return 0.5
        return max(0.0, 1.0 - (rank - 1) / 20.0)


def diversity_score(results: list[ScoredResult]) -> float:
    """How many *kinds* of source the result set draws on, in [0, 1].

    Reported rather than optimised. Diversity is enforced structurally — the
    collector caps results per domain and per source — and a search that
    genuinely has one good source should say so, not be penalised for it.
    """
    if not results:
        return 0.0
    kinds = {result.hit.source_kind for result in results}
    return min(1.0, len(kinds) / float(len(SourceKind)))
