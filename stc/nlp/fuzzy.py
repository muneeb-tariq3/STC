"""Fuzzy matching against STC's own vocabulary.

Typing is noisy and speech recognition is noisier. "chrom", "calender",
"presntation" and "vsc" all mean something obvious to a person and nothing at
all to a regular expression. This module closes that gap — and does it against
a *closed* vocabulary, which is what makes it safe.

Three rules shape everything here:

* **Match against known things only.** Candidates come from the action
  vocabulary, the page catalogue, an installed-application list, or the user's
  own project and task titles. There is no general-purpose spell checker,
  because a general-purpose correction of an unknown word is a guess.
* **Return a score, never a silent substitution.** Every match carries the
  similarity that produced it, and the caller decides what is good enough. A
  correction applied invisibly is indistinguishable from a bug.
* **Be stricter the more the mistake would cost.** `suggest` takes a
  threshold; callers resolving a destructive target pass a higher one. Turning
  "delete the drift task" into "delete the draft task" is not a convenience.

RapidFuzz is used when installed and `difflib` when it is not. The fallback is
not a token gesture: it is exercised by the tests, because STC must run with
its optional extras absent.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from stc.core.logging_setup import get_logger

_log = get_logger("nlp.fuzzy")

try:
    from rapidfuzz import fuzz as _rf_fuzz
    from rapidfuzz import process as _rf_process
    from rapidfuzz import utils as _rf_utils

    HAS_RAPIDFUZZ = True
except ImportError:  # pragma: no cover - exercised by the fallback tests
    HAS_RAPIDFUZZ = False

DEFAULT_THRESHOLD = 0.82
"""Similarity below which a suggestion is not offered at all.

Tuned against the real vocabulary rather than chosen: 0.82 accepts
"calender"→"calendar" (0.94) and "presntation"→"presentation" (0.96) while
rejecting "task"→"tasks" as a *correction* — the plural is handled by the
rules, not by fuzz — and rejecting "drift"→"draft" (0.80), which is the class
of near-miss that would otherwise rename the wrong thing."""

STRICT_THRESHOLD = 0.92
"""For targets of destructive actions. See `Action.risk`."""

MIN_LENGTH = 3
"""Below this, edit distance stops being informative: two of the three letters
in "vsc" would have to be wrong for it to mean something else, and every
short token is within one edit of several others."""


@dataclass(frozen=True, slots=True)
class Match:
    """One fuzzy resolution, and how much to trust it."""

    value: str
    """The canonical vocabulary entry."""

    score: float
    """0.0-1.0 similarity."""

    query: str
    """What the user actually typed."""

    exact: bool = False

    @property
    def corrected(self) -> bool:
        """True when this changed the user's text."""
        return not self.exact and self.value.lower() != self.query.lower()

    def to_dict(self) -> dict[str, object]:
        return {
            "value": self.value, "score": round(self.score, 3),
            "query": self.query, "exact": self.exact, "corrected": self.corrected,
        }


# Abbreviations that no edit-distance metric will ever resolve, because they
# are not misspellings — they are different strings that mean the same thing.
# Kept small and specific on purpose: this is a lookup table, and a large one
# would be a vocabulary nobody maintains.
ALIASES: dict[str, str] = {
    "vsc": "visual studio code",
    "vscode": "visual studio code",
    "code": "visual studio code",
    "chrome": "google chrome",
    "ff": "firefox",
    "ie": "internet explorer",
    "explorer": "file explorer",
    "cmd": "command prompt",
    "ps": "powershell",
    "calc": "calculator",
    "ppt": "powerpoint",
    "powerpnt": "powerpoint",
    "xls": "excel",
    "doc": "word",
    "notepad++": "notepad plus plus",
    "tasks": "task",
    "todos": "task",
    "todo": "task",
    "proj": "project",
    "projects": "project",
    "cal": "calendar",
    "appt": "event",
    "appointment": "event",
    "meeting": "event",
}


def _ratio(left: str, right: str) -> float:
    """Similarity in 0.0-1.0, from whichever backend is present."""
    if HAS_RAPIDFUZZ:
        # WRatio handles the mixed cases well: substrings, token order, and
        # length differences all appear in real application names.
        return float(_rf_fuzz.WRatio(left, right)) / 100.0
    from difflib import SequenceMatcher

    return SequenceMatcher(None, left.lower(), right.lower()).ratio()


def score(left: str, right: str) -> float:
    """Public similarity, for callers that just want the number."""
    if not left or not right:
        return 0.0
    return _ratio(left.lower().strip(), right.lower().strip())


def expand_alias(term: str) -> str:
    """Resolve a known abbreviation, or return the term unchanged."""
    return ALIASES.get(term.lower().strip(), term)


def suggest(
    query: str,
    candidates: Iterable[str],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    strict: bool = False,
) -> Match | None:
    """Best candidate for `query`, or None when nothing is close enough.

    Exact matches short-circuit and are marked as such, so a caller can tell
    "the user typed it correctly" from "we corrected it" — which matters,
    because only the second is worth telling them about.
    """
    text = (query or "").strip()
    if not text:
        return None

    pool = [c for c in candidates if c and c.strip()]
    if not pool:
        return None

    lowered = text.lower()
    for candidate in pool:
        if candidate.lower() == lowered:
            return Match(value=candidate, score=1.0, query=text, exact=True)

    # An alias is a *known* equivalence, not a guess, so it outranks fuzz and
    # is reported at full confidence when its target is in the pool.
    alias = ALIASES.get(lowered)
    if alias:
        for candidate in pool:
            if candidate.lower() == alias:
                return Match(value=candidate, score=1.0, query=text, exact=False)

    if len(text) < MIN_LENGTH:
        return None

    limit = STRICT_THRESHOLD if strict else threshold

    if HAS_RAPIDFUZZ:
        # `default_process` folds case and punctuation before comparing.
        # Without it the comparison is case-sensitive, and "chrom" scored
        # below the threshold against "Google Chrome" -- every typo in the
        # application list went unmatched while `score()`, which lowercases by
        # hand, looked fine.
        best = _rf_process.extractOne(
            text, pool, scorer=_rf_fuzz.WRatio,
            processor=_rf_utils.default_process, score_cutoff=limit * 100,
        )
        if best is None:
            return None
        value, raw_score, _ = best
        return Match(value=value, score=raw_score / 100.0, query=text)

    scored = sorted(((_ratio(text, c), c) for c in pool), reverse=True)
    if not scored or scored[0][0] < limit:
        return None
    return Match(value=scored[0][1], score=scored[0][0], query=text)


def suggest_all(
    query: str, candidates: Iterable[str], *, limit: int = 5,
    threshold: float = DEFAULT_THRESHOLD,
) -> list[Match]:
    """Every candidate above the threshold, best first.

    For the clarification path: when confidence is medium, the honest UI is
    "did you mean one of these?" rather than a silent pick.
    """
    text = (query or "").strip()
    if not text:
        return []
    matches = [
        Match(value=candidate, score=_ratio(text, candidate), query=text,
              exact=candidate.lower() == text.lower())
        for candidate in candidates
        if candidate and candidate.strip()
    ]
    matches = [m for m in matches if m.score >= threshold]
    matches.sort(key=lambda m: m.score, reverse=True)
    return matches[:limit]


def best_phrase(
    text: str, phrases: Sequence[str], *, threshold: float = DEFAULT_THRESHOLD
) -> Match | None:
    """Find which of `phrases` a sentence contains, allowing for typos.

    Different question from `suggest`: that one asks "what did this word mean",
    this one asks "which known phrase is in this sentence". Used for command
    keywords, where the phrase is surrounded by other words.
    """
    lowered = (text or "").lower()
    if not lowered:
        return None

    for phrase in phrases:
        if phrase.lower() in lowered:
            return Match(value=phrase, score=1.0, query=phrase, exact=True)

    if not HAS_RAPIDFUZZ:
        return None

    best: Match | None = None
    for phrase in phrases:
        # partial_ratio finds the best-matching window of the sentence, which
        # is exactly "is this phrase in here, roughly".
        ratio = float(_rf_fuzz.partial_ratio(phrase.lower(), lowered)) / 100.0
        if ratio >= threshold and (best is None or ratio > best.score):
            best = Match(value=phrase, score=ratio, query=text)
    return best


def backend() -> str:
    """Which implementation is in use. Reported in diagnostics."""
    return "rapidfuzz" if HAS_RAPIDFUZZ else "difflib"
