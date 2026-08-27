"""Deterministic text algorithms — the whole of the "intelligence" in search.

Nothing in this module learns, infers or generates. It counts, compares and
splits, and every function is a pure function of its arguments, so the same
query over the same pages produces the same ranking on every machine and in
every test run. That property is the reason the search subsystem has no model
in it: the parts a language model would be asked to do here — deciding what a
page is about, whether two pages are about the same thing, which sentence
answers the question — are all measurable, and measuring them costs
microseconds instead of seconds.

The implementations are the textbook ones: a stop-word list, term frequency,
inverse document frequency over the pages actually collected, cosine
similarity between TF-IDF vectors, and Jaccard over word shingles for
near-duplicate detection. They are here in full rather than pulled from
scikit-learn for the same reason `dom.py` is: a local desktop application
should not carry a 40 MB scientific stack to count words.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Sequence

STOPWORDS = frozenset("""
a about above after again against all am an and any are aren as at be because
been before being below between both but by can cannot could couldn did didn
do does doesn doing don down during each few for from further had hadn has
hasn have haven having he her here hers herself him himself his how i if in
into is isn it its itself just me more most my myself no nor not now of off on
once only or other ought our ours ourselves out over own same shan she should
shouldn so some such than that the their theirs them themselves then there
these they this those through to too under until up very was wasn we were
weren what when where which while who whom why will with won would wouldn you
your yours yourself yourselves
""".split())

_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+#.-]*")
_SENTENCE_END = re.compile(r"(?<=[.!?])[\s]+(?=[A-Z0-9\"'(\[])")
_WS = re.compile(r"\s+")

# Dates a page states about itself. Only formats that are unambiguous are
# matched: "03/04/2024" is not, because two thirds of the world disagrees on
# what it means, and a wrong date shown next to a result is worse than none.
_MONTHS = (
    "january february march april may june july august september october "
    "november december"
).split()
_MONTH_INDEX = {name: index + 1 for index, name in enumerate(_MONTHS)}
_MONTH_INDEX.update({name[:3]: index + 1 for index, name in enumerate(_MONTHS)})

_ISO_DATE = re.compile(r"\b(20\d{2}|19\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")
_LONG_DATE = re.compile(
    r"\b(\d{1,2})\s+(" + "|".join(_MONTHS) + r"|" + "|".join(m[:3] for m in _MONTHS)
    + r")\.?\s+((?:19|20)\d{2})\b",
    re.IGNORECASE,
)
_US_DATE = re.compile(
    r"\b(" + "|".join(_MONTHS) + r"|" + "|".join(m[:3] for m in _MONTHS)
    + r")\.?\s+(\d{1,2}),?\s+((?:19|20)\d{2})\b",
    re.IGNORECASE,
)

PROBLEM_MARKERS = (
    "error", "fails", "failing", "failed", "issue", "bug", "problem",
    "crash", "crashes", "not working", "doesn't work", "does not work",
    "cannot", "can't", "unable to", "broken", "stuck", "freezes", "hangs",
    "exception", "traceback", "regression", "reproduce",
)
"""Phrases that mark a sentence as describing the problem. Used to label a
passage, never to decide whether a page is relevant."""

SOLUTION_MARKERS = (
    "fix", "fixed", "fixes", "solution", "solved", "resolve", "resolved",
    "workaround", "try", "install", "update", "upgrade", "disable", "enable",
    "run the", "you need to", "worked for me", "this works", "instead of",
    "set the", "change the", "reinstall", "restart",
)


def collapse(text: str) -> str:
    """Whitespace-normalised text. The first step of nearly everything here."""
    return _WS.sub(" ", (text or "").replace(" ", " ")).strip()


def tokenize(text: str) -> list[str]:
    """Lower-cased word tokens, keeping the shapes technical queries need.

    `+`, `#`, `.` and `-` survive inside a token so that `c++`, `c#`,
    `asyncio.run` and `windows-11` stay single terms. Splitting them would
    make a search for "C++" a search for "c".
    """
    return [match.group(0).lower() for match in _WORD.finditer(text or "")]


def content_terms(text: str) -> list[str]:
    """Tokens worth matching on: no stop words, nothing one character long."""
    return [
        token for token in tokenize(text)
        if len(token) > 1 and token not in STOPWORDS
    ]


def sentences(text: str) -> list[str]:
    """Split into sentences, conservatively.

    Splitting on every full stop would cut "asyncio.run" and "Fig. 2" in half,
    so a break requires whitespace and a capital or a digit after the
    punctuation. Newlines are treated as hard breaks, because extracted
    paragraphs are already one idea each.
    """
    out: list[str] = []
    for block in (text or "").splitlines():
        block = collapse(block)
        if not block:
            continue
        for part in _SENTENCE_END.split(block):
            part = part.strip()
            if part:
                out.append(part)
    return out


def term_frequency(terms: Sequence[str]) -> dict[str, float]:
    """Counts normalised by length, so a long page has no advantage."""
    if not terms:
        return {}
    counts = Counter(terms)
    total = float(len(terms))
    return {term: count / total for term, count in counts.items()}


class IdfIndex:
    """Inverse document frequency over the documents actually collected.

    Built per search rather than from a fixed corpus, which is what makes it
    useful at this scale: within one result set, a term that appears on every
    page (the product name, usually) carries no discriminating information,
    and a term that appears on two carries a great deal.
    """

    def __init__(self, documents: Iterable[Sequence[str]]) -> None:
        self._documents = 0
        self._appearances: Counter[str] = Counter()
        for terms in documents:
            self._documents += 1
            self._appearances.update(set(terms))

    @property
    def documents(self) -> int:
        return self._documents

    def idf(self, term: str) -> float:
        """Smoothed IDF; never zero, so a universal term still contributes."""
        appearances = self._appearances.get(term, 0)
        return math.log((self._documents + 1) / (appearances + 1)) + 1.0

    def vector(self, terms: Sequence[str]) -> dict[str, float]:
        frequencies = term_frequency(terms)
        return {term: value * self.idf(term) for term, value in frequencies.items()}


def cosine(left: dict[str, float], right: dict[str, float]) -> float:
    """Cosine similarity of two sparse vectors, in [0, 1] for non-negative input."""
    if not left or not right:
        return 0.0
    shared = set(left) & set(right)
    if not shared:
        return 0.0
    dot = sum(left[term] * right[term] for term in shared)
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    union = len(left | right)
    return len(left & right) / union if union else 0.0


def shingles(text: str, size: int = 4) -> set[str]:
    """Overlapping word n-grams — the near-duplicate detector's unit.

    Word shingles rather than character ones: two pages that syndicate the
    same article differ in punctuation and boilerplate but repeat long word
    sequences exactly, which is precisely what this catches and what a
    bag-of-words comparison misses.
    """
    terms = content_terms(text)
    if len(terms) < size:
        return {" ".join(terms)} if terms else set()
    return {" ".join(terms[index:index + size]) for index in range(len(terms) - size + 1)}


def near_duplicate(left: str, right: str, threshold: float = 0.72) -> bool:
    return jaccard(shingles(left), shingles(right)) >= threshold


def coverage(query_terms: Sequence[str], text: str) -> float:
    """The share of the query's own words this text contains, in [0, 1]."""
    wanted = {term for term in query_terms if term not in STOPWORDS}
    if not wanted:
        return 0.0
    present = set(tokenize(text))
    hit = sum(1 for term in wanted if term in present)
    return hit / len(wanted)


def phrase_hits(text: str, phrase: str) -> int:
    """How many times the query appears as a contiguous phrase."""
    needle = collapse(phrase).lower()
    if len(needle) < 3:
        return 0
    haystack = collapse(text).lower()
    return haystack.count(needle)


def marker_kind(text: str) -> str:
    """"problem", "solution" or "info" for one sentence.

    Phrase matching against two fixed lists. It labels a passage so the deep
    results can show a problem next to what people did about it; it never
    changes a score, because a page full of the word "fix" is not thereby a
    better answer.
    """
    lowered = " " + collapse(text).lower() + " "
    solution = sum(1 for marker in SOLUTION_MARKERS if marker in lowered)
    problem = sum(1 for marker in PROBLEM_MARKERS if marker in lowered)
    if solution > problem and solution:
        return "solution"
    if problem:
        return "problem"
    return "info"


def detect_date(text: str) -> str:
    """An ISO date the text actually states, or "".

    Three unambiguous formats and nothing else. A search result showing a
    publication date the page never gave would be a fabrication, so the
    absence of a match is reported as absence rather than filled in from the
    fetch time.
    """
    if not text:
        return ""
    window = text[:4000]

    match = _ISO_DATE.search(window)
    if match:
        return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"

    match = _LONG_DATE.search(window)
    if match:
        month = _MONTH_INDEX.get(match.group(2).lower()[:3], 0)
        if month:
            return f"{match.group(3)}-{month:02d}-{int(match.group(1)):02d}"

    match = _US_DATE.search(window)
    if match:
        month = _MONTH_INDEX.get(match.group(1).lower()[:3], 0)
        if month:
            return f"{match.group(3)}-{month:02d}-{int(match.group(2)):02d}"

    return ""


def freshness(published: str, today: str) -> float:
    """A gentle recency bonus in [0, 1] from two ISO dates.

    Gentle on purpose, and capped: for most questions a five-year-old answer
    that is correct beats a fresh one that is not, so this is one signal among
    nine rather than a sort key. An unparseable or absent date scores neutral,
    never negative — a page is not worse for having declined to date itself.
    """
    if not published or not today:
        return 0.5
    try:
        year, month, day = (int(part) for part in published.split("-"))
        now_year, now_month, now_day = (int(part) for part in today.split("-"))
    except (ValueError, TypeError):
        return 0.5
    days = (now_year - year) * 365 + (now_month - month) * 30 + (now_day - day)
    if days < 0:
        return 0.5
    if days <= 180:
        return 1.0
    if days >= 5 * 365:
        return 0.15
    return max(0.15, 1.0 - (days - 180) / (5 * 365 - 180) * 0.85)


def truncate(text: str, limit: int) -> str:
    """Cut to a length at a word boundary, with an ellipsis when cut."""
    text = collapse(text)
    if limit <= 0 or len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    if space > limit * 0.6:
        cut = cut[:space]
    return cut.rstrip(" ,;:.") + "…"
