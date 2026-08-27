"""Cross-source grouping — what deep search adds over a longer result list.

The question a deep search answers is not "what pages exist" but "what is
being said, and by how many independent places". So results that are about the
same thing are grouped, and the group carries every source that supports it,
each with its own title, its own URL and its own passage.

The clustering is greedy single-pass agglomeration over TF-IDF vectors, which
is the right shape for this problem: there are twenty or thirty items, the
order is meaningful (highest scoring first), and a deterministic result matters
more than an optimal one. Two items join when their cosine similarity crosses
a threshold and they are not the same page.

What this module will not do:

* **It will not write a summary.** `Finding.statement` is a passage copied out
  of the highest-scoring member. Nothing here composes a sentence, because a
  composed sentence is a claim STC would be making rather than reporting.
* **It will not call agreement consensus.** A group knows how many distinct
  sources it has and how many kinds of source; the UI states the count. Three
  pages quoting each other is not three sources agreeing, and no arithmetic
  available here can tell the difference — so the number is reported and the
  judgement is left to the reader.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from stc.research.information import InformationCollectorEngine
from stc.research.models import Finding, ScoredResult
from stc.research.textkit import content_terms, cosine, truncate


@dataclass(slots=True)
class GroupingLimits:
    similarity_threshold: float = 0.26
    """Low enough that two pages about the same error group, high enough that
    two pages about the same product do not. Tuned against real result sets;
    a higher value produces one group per page, which is not grouping."""

    max_findings: int = 8
    max_supports: int = 6
    min_group_score: float = 0.05
    statement_chars: int = 360
    label_terms: int = 4


def _vector_text(result: ScoredResult) -> str:
    """What a result is compared *on*.

    Title plus its best passages, not the whole page: a full page brings in
    its navigation vocabulary and its unrelated sections, and two long pages
    about different things start to look similar simply for being long.
    """
    passages = " ".join(passage.text for passage in result.passages[:2])
    return f"{result.hit.title} {result.hit.title} {passages or result.hit.snippet}"


def group_results(
    results: list[ScoredResult],
    engine: InformationCollectorEngine,
    limits: GroupingLimits | None = None,
) -> list[Finding]:
    """Cluster ranked results into findings, best first."""
    limits = limits or GroupingLimits()
    if not results:
        return []

    vectors = [engine.vector(_vector_text(result)) for result in results]
    clusters: list[list[int]] = []
    centroids: list[dict[str, float]] = []

    for index, vector in enumerate(vectors):
        placed = False
        for cluster_index, centroid in enumerate(centroids):
            if cosine(vector, centroid) >= limits.similarity_threshold:
                clusters[cluster_index].append(index)
                centroids[cluster_index] = _merge(centroid, vector, len(clusters[cluster_index]))
                placed = True
                break
        if not placed:
            clusters.append([index])
            centroids.append(dict(vector))

    findings: list[Finding] = []
    for cluster_index, members in enumerate(clusters):
        supports = [results[index] for index in members][: limits.max_supports]
        leader = supports[0]
        score = _cluster_score(supports)
        if score < limits.min_group_score:
            continue
        keywords = _keywords(supports, limits.label_terms)
        findings.append(Finding(
            key=f"g{cluster_index + 1}",
            label=leader.hit.title,
            statement=truncate(leader.best_passage, limits.statement_chars),
            keywords=keywords,
            supports=supports,
            score=score,
        ))

    findings.sort(key=lambda finding: finding.score, reverse=True)
    return findings[: limits.max_findings]


def _merge(centroid: dict[str, float], vector: dict[str, float], size: int) -> dict[str, float]:
    """Running mean of a cluster's vectors.

    Averaging rather than keeping the first member's vector matters for the
    third and fourth members: a cluster seeded by a short title would
    otherwise keep matching only short titles.
    """
    merged = dict(centroid)
    weight = 1.0 / max(1, size)
    for term, value in vector.items():
        merged[term] = merged.get(term, 0.0) * (1 - weight) + value * weight
    return merged


def _cluster_score(supports: list[ScoredResult]) -> float:
    """A group is as good as its best member, plus a little for corroboration.

    The bonus is small and saturates at three sources. Being discussed in
    several places is weak evidence that a finding matters; it is not evidence
    that it is correct, and a scoring rule that treated it as such would rank
    a popular wrong answer above a correct unpopular one.
    """
    if not supports:
        return 0.0
    best = supports[0].score
    distinct = len({result.hit.source_id or result.hit.domain for result in supports})
    kinds = len({result.hit.source_kind for result in supports})
    corroboration = min(0.12, 0.04 * (distinct - 1)) + min(0.06, 0.03 * (kinds - 1))
    return min(1.0, best + corroboration)


def _keywords(supports: list[ScoredResult], count: int) -> list[str]:
    """The terms this group has in common, for its label.

    Frequency across members rather than TF-IDF: the point is what the group
    shares, and a term that appears in every member is exactly what is wanted
    here — the opposite of what IDF selects for.
    """
    counter: Counter[str] = Counter()
    for result in supports:
        terms = set(content_terms(f"{result.hit.title} {result.best_passage}"))
        counter.update(terms)
    threshold = max(2, (len(supports) + 1) // 2)
    shared = [term for term, seen in counter.most_common(40) if seen >= threshold]
    if not shared:
        shared = [term for term, _ in counter.most_common(count)]
    return shared[:count]
