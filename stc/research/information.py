"""The information collector: what a page actually says about the query.

A ranked list of links is a search engine from 1998. What makes this useful on
a machine with no cloud behind it is that the passages are pulled out here,
locally, deterministically, and shown next to the source they came from — so
the user reads the answer rather than opening five tabs to look for it.

Nothing in this file writes prose. Every passage it returns is a span of text
copied verbatim out of a page, chosen by arithmetic:

* term overlap with the query, weighted by TF-IDF over the pages this search
  actually collected — a term that is on every page carries no information,
  and IDF is how that is measured rather than guessed;
* whole-phrase matches, which are worth more than the same words scattered;
* the heading a paragraph sits under, because a paragraph under a heading that
  matches the query is answering it;
* position, mildly — the first paragraphs of a page state its subject;
* and a penalty for near-duplicates, so three sites syndicating one sentence
  do not spend three passages saying it.

The problem/solution labelling is phrase matching against two fixed lists. It
labels; it never scores. A page is not more relevant for containing the word
"fix", and pretending otherwise is how a ranker learns to prefer SEO spam.
"""

from __future__ import annotations

from dataclasses import dataclass

from stc.research.models import Passage, PassageKind, ScoredResult
from stc.research.textkit import (
    IdfIndex,
    collapse,
    content_terms,
    cosine,
    coverage,
    jaccard,
    marker_kind,
    phrase_hits,
    sentences,
    shingles,
    truncate,
)


@dataclass(slots=True)
class InformationLimits:
    """How much text a result may contribute, and how much is shown."""

    passages_per_result: int = 3
    passage_chars: int = 420
    min_passage_chars: int = 60
    max_paragraphs_considered: int = 90
    duplicate_threshold: float = 0.6


class InformationCollectorEngine:
    """Reads collected pages and produces the passages worth showing.

    Built once per search: the IDF index it scores against is the set of pages
    this search collected, which is what lets it tell a term that identifies a
    page from a term that merely appears on all of them.
    """

    def __init__(self, limits: InformationLimits | None = None) -> None:
        self._limits = limits or InformationLimits()
        self._idf = IdfIndex([])
        self._query_terms: list[str] = []
        self._query_vector: dict[str, float] = {}
        self._query_text = ""

    # --- setup ---------------------------------------------------------------

    def prepare(self, query: str, results: list[ScoredResult]) -> None:
        """Build the index for this search. Cheap: a few thousand tokens."""
        self._query_text = collapse(query)
        self._query_terms = content_terms(query)
        documents: list[list[str]] = []
        for result in results:
            documents.append(content_terms(self._corpus_text(result)))
        self._idf = IdfIndex(documents)
        self._query_vector = self._idf.vector(self._query_terms)

    @property
    def idf(self) -> IdfIndex:
        return self._idf

    def vector(self, text: str) -> dict[str, float]:
        return self._idf.vector(content_terms(text))

    def query_similarity(self, text: str) -> float:
        """Cosine between the query and a piece of text, in [0, 1]."""
        if not self._query_vector:
            return 0.0
        return cosine(self._query_vector, self.vector(text))

    @staticmethod
    def _corpus_text(result: ScoredResult) -> str:
        document = result.document
        if document is not None and document.ok:
            return " ".join([document.title, *document.headings, *document.paragraphs])
        return f"{result.hit.title} {result.hit.snippet}"

    # --- passages ------------------------------------------------------------

    def passages(self, result: ScoredResult) -> list[Passage]:
        """The best spans of this result, most useful first.

        When a page could not be read — blocked, JavaScript-only, a dead link
        — the provider's own snippet is returned as the single passage. It is
        labelled as such by `ScoredResult.extracted` being false, so the UI can
        say "from the search result" rather than implying the page was read.
        """
        limits = self._limits
        document = result.document
        if document is None or not document.ok:
            snippet = collapse(result.hit.snippet)
            if not snippet:
                return []
            return [Passage(
                text=truncate(snippet, limits.passage_chars),
                score=self._score_text(snippet, ""),
                kind=PassageKind(marker_kind(snippet)),
            )]

        headings = document.headings
        candidates: list[Passage] = []
        for index, paragraph in enumerate(document.paragraphs[: limits.max_paragraphs_considered]):
            text = collapse(paragraph)
            if len(text) < limits.min_passage_chars:
                continue
            heading = self._nearest_heading(text, headings)
            score = self._score_text(text, heading)
            # Early paragraphs describe the page; later ones elaborate. A
            # small, decaying bonus rather than a sort key.
            score += max(0.0, 0.06 - index * 0.004)
            candidates.append(Passage(
                text=text,
                score=score,
                heading=heading,
                kind=PassageKind(marker_kind(text)),
            ))

        candidates.sort(key=lambda passage: passage.score, reverse=True)
        chosen: list[Passage] = []
        fingerprints: list[set[str]] = []
        for passage in candidates:
            fingerprint = shingles(passage.text, 4)
            if any(
                jaccard(fingerprint, seen) >= limits.duplicate_threshold
                for seen in fingerprints
            ):
                continue
            fingerprints.append(fingerprint)
            passage.text = self._trim_to_sentences(passage.text, limits.passage_chars)
            chosen.append(passage)
            if len(chosen) >= limits.passages_per_result:
                break

        if not chosen and document.paragraphs:
            first = collapse(document.paragraphs[0])
            chosen.append(Passage(
                text=truncate(first, limits.passage_chars),
                score=self._score_text(first, ""),
                kind=PassageKind(marker_kind(first)),
            ))
        return chosen

    def _score_text(self, text: str, heading: str) -> float:
        """How much this text has to do with the query. Explainable by design."""
        overlap = coverage(self._query_terms, text)
        similarity = self.query_similarity(text)
        phrase = 1.0 if phrase_hits(text, self._query_text) else 0.0
        heading_match = coverage(self._query_terms, heading) if heading else 0.0
        return (
            overlap * 0.45
            + similarity * 0.30
            + phrase * 0.15
            + heading_match * 0.10
        )

    def _nearest_heading(self, paragraph: str, headings: list[str]) -> str:
        """The heading whose words this paragraph shares most.

        A positional model would be better and is not available: extraction
        flattens the document, and reconstructing the heading hierarchy costs
        more than this approximation is worth.
        """
        if not headings:
            return ""
        terms = set(content_terms(paragraph))
        if not terms:
            return ""
        best, best_score = "", 0.0
        for heading in headings:
            heading_terms = set(content_terms(heading))
            if not heading_terms:
                continue
            score = len(terms & heading_terms) / len(heading_terms)
            if score > best_score:
                best, best_score = heading, score
        return best if best_score >= 0.34 else ""

    @staticmethod
    def _trim_to_sentences(text: str, limit: int) -> str:
        """Cut a passage at a sentence boundary rather than mid-word.

        A passage that stops in the middle of a clause reads as a broken
        quotation, and a quotation is what this is: the text belongs to the
        page, and STC is only choosing where to stop reading.
        """
        if len(text) <= limit:
            return text
        kept: list[str] = []
        total = 0
        for sentence in sentences(text):
            if total and total + len(sentence) > limit:
                break
            kept.append(sentence)
            total += len(sentence) + 1
        joined = " ".join(kept).strip()
        return joined if joined else truncate(text, limit)

    # --- de-duplication across results ---------------------------------------

    def drop_duplicate_content(self, results: list[ScoredResult]) -> list[ScoredResult]:
        """Remove results whose text repeats one already kept.

        Syndication and mirror sites are the common case, and the URL-level
        de-duplication in the collector cannot see them: two different
        addresses, the same article. Comparison is on word shingles of the
        title plus the best passage, which is enough to catch a copy and not
        so much that two pages about one topic collapse into one.
        """
        kept: list[ScoredResult] = []
        fingerprints: list[set[str]] = []
        for result in results:
            body = f"{result.hit.title} {result.best_passage}"
            fingerprint = shingles(body, 5)
            if any(jaccard(fingerprint, seen) >= 0.7 for seen in fingerprints):
                continue
            fingerprints.append(fingerprint)
            kept.append(result)
        return kept
