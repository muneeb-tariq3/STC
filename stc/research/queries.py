"""Query normalisation and the deterministic deep-search planner.

The rule that shapes this module: **normalisation cleans a query, it does not
rewrite it.** A search engine that decides the user meant something else is a
search engine the user cannot steer, and there is no model here to make that
judgement anyway. So punctuation noise, conversational filler and accidental
repetition go; names, numbers, versions, error strings, quoted phrases and
URLs stay exactly as they were typed.

The deep planner produces a small number of *variations* of the same query,
each with a stated purpose. It never produces a question the user did not ask:
a variation is the query plus a term the query itself implies (a
troubleshooting query gains "fix"), or the query with its filler stripped —
nothing invented, and each one recorded so a result can be traced back to the
exact text that found it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote

from stc.research.textkit import STOPWORDS, collapse, content_terms, tokenize

MAX_QUERY_CHARS = 240
"""Longer than any real query and short enough that a pasted document cannot
become a search. Providers truncate around here anyway."""

MIN_QUERY_CHARS = 2

_QUOTED = re.compile(r'"([^"]{2,120})"')
_URL = re.compile(r"\bhttps?://[^\s\"'<>]+", re.IGNORECASE)
_PERCENT = re.compile(r"%[0-9A-Fa-f]{2}")
_NOISE = re.compile(r"[‘’“”`]|[!?]{2,}|\s*[|]\s*")

# Leading conversational wrappers. Stripped only from the *front* of a query
# and only as whole phrases, so "how to search for a file" keeps its "search
# for" and "search for windows updates" loses it.
_FILLER_PREFIXES = (
    "please", "can you", "could you", "would you", "i want to know",
    "i want to", "i need to know", "i need to", "i would like to",
    "tell me about", "tell me", "show me", "find me", "find out",
    "look up", "search for", "search the web for", "search", "google",
    "help me", "let me know",
)

_FILLER_SUFFIXES = ("for me", "please", "thanks", "thank you", "on the web")

# Query shapes that make a variation worth generating. Deterministic lookups,
# not classification: the presence of one of these words is the whole test.
_PROBLEM_WORDS = frozenset({
    "error", "errors", "fail", "fails", "failed", "failing", "issue", "issues",
    "bug", "bugs", "crash", "crashes", "crashing", "problem", "problems",
    "broken", "stuck", "freeze", "freezes", "freezing", "hang", "hangs",
    "slow", "not", "cannot", "can't", "won't", "wont", "unable", "exception",
    "traceback", "blue", "bsod", "100%",
})
_SOLUTION_WORDS = frozenset({
    "fix", "fixes", "solve", "solution", "solutions", "workaround", "repair",
    "resolve", "how",
})
_REFERENCE_WORDS = frozenset({
    "what", "who", "when", "define", "definition", "meaning", "history",
    "explain", "explained", "overview", "is",
})


@dataclass(slots=True)
class NormalizedQuery:
    """A cleaned query and the parts of it worth keeping separate."""

    raw: str
    text: str
    terms: list[str] = field(default_factory=list)
    phrases: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return len(self.text) >= MIN_QUERY_CHARS

    @property
    def looks_like_problem(self) -> bool:
        return bool(_PROBLEM_WORDS & set(tokenize(self.text)))

    @property
    def looks_like_reference(self) -> bool:
        tokens = tokenize(self.text)
        return bool(tokens) and tokens[0] in _REFERENCE_WORDS

    @property
    def has_solution_word(self) -> bool:
        return bool(_SOLUTION_WORDS & set(tokenize(self.text)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw": self.raw,
            "text": self.text,
            "terms": list(self.terms),
            "phrases": list(self.phrases),
            "urls": list(self.urls),
        }


@dataclass(slots=True)
class QueryVariant:
    """One query that will actually be sent, and why it exists."""

    text: str
    purpose: str
    """"base", "core", "troubleshooting", "phrase" — shown in the log and
    carried on every hit it produces."""

    def to_dict(self) -> dict[str, str]:
        return {"text": self.text, "purpose": self.purpose}


@dataclass(slots=True)
class QueryPlan:
    """What a search will ask, in order."""

    normalized: NormalizedQuery
    variants: list[QueryVariant] = field(default_factory=list)

    @property
    def primary(self) -> str:
        return self.variants[0].text if self.variants else self.normalized.text

    def texts(self) -> list[str]:
        return [variant.text for variant in self.variants]

    def to_dict(self) -> dict[str, Any]:
        return {
            "normalized": self.normalized.to_dict(),
            "variants": [variant.to_dict() for variant in self.variants],
        }


def _strip_filler(text: str) -> str:
    """Remove conversational wrapping, leaving the question itself."""
    changed = True
    while changed:
        changed = False
        lowered = text.lower()
        for prefix in _FILLER_PREFIXES:
            if lowered.startswith(prefix + " ") and len(text) > len(prefix) + 3:
                text = text[len(prefix):].lstrip(" ,:")
                changed = True
                break
        lowered = text.lower()
        for suffix in _FILLER_SUFFIXES:
            if lowered.endswith(" " + suffix):
                text = text[: -len(suffix)].rstrip(" ,")
                changed = True
                break
    return text.strip()


def _drop_repeats(text: str, protected: list[str]) -> str:
    """Collapse a term repeated verbatim, keeping the first occurrence.

    "windows update error windows update" is a real thing users type — usually
    from editing a query in place — and the repetition dilutes every score
    that divides by length. Anything inside quotes is left alone, because a
    repeated word inside a phrase is part of the phrase.
    """
    guard = {phrase.lower() for phrase in protected}
    seen: set[str] = set()
    kept: list[str] = []
    for word in text.split():
        key = word.lower().strip(".,;:!?")
        if key in guard or key in STOPWORDS or len(key) < 3:
            kept.append(word)
            continue
        if key in seen:
            continue
        seen.add(key)
        kept.append(word)
    return " ".join(kept)


def normalize_query(raw: str) -> NormalizedQuery:
    """Clean a query without changing what it asks."""
    text = (raw or "").strip()
    if _PERCENT.search(text) and "://" not in text:
        # A query pasted out of an address bar arrives percent-encoded. Decode
        # it, but never a URL, whose encoding is part of its identity.
        decoded = unquote(text)
        if decoded != text and "%" not in decoded:
            text = decoded

    urls = _URL.findall(text)
    phrases = [collapse(match) for match in _QUOTED.findall(text)]

    cleaned = _NOISE.sub(" ", text)
    cleaned = collapse(cleaned)
    if not urls:
        # Trailing punctuation only. Interior punctuation belongs to versions,
        # file names and error strings.
        cleaned = re.sub(r"[\s]*[?.!,;:]+$", "", cleaned)
    cleaned = _strip_filler(cleaned) or collapse(text)
    cleaned = _drop_repeats(cleaned, phrases)
    cleaned = cleaned[:MAX_QUERY_CHARS].strip()

    return NormalizedQuery(
        raw=collapse(raw or ""),
        text=cleaned,
        terms=content_terms(cleaned),
        phrases=phrases,
        urls=urls,
    )


def plan_web(normalized: NormalizedQuery) -> QueryPlan:
    """Web mode asks once. Speed is the mode's whole point."""
    return QueryPlan(normalized, [QueryVariant(normalized.text, "base")])


def plan_deep(normalized: NormalizedQuery, max_variants: int = 3) -> QueryPlan:
    """Deep mode asks a few related questions, all derived by rule.

    Order matters: the base query is always first and always sent, so a
    variation can only ever *add* coverage. Each rule fires on a property of
    the query itself, and a query that triggers no rule is searched once —
    which is the correct outcome rather than a missed opportunity, because a
    variation nobody can justify is a page fetch nobody needed.
    """
    variants = [QueryVariant(normalized.text, "base")]
    seen = {normalized.text.lower()}

    def add(text: str, purpose: str) -> None:
        text = collapse(text)[:MAX_QUERY_CHARS]
        if not text or text.lower() in seen or len(variants) >= max_variants:
            return
        seen.add(text.lower())
        variants.append(QueryVariant(text, purpose))

    # A problem that does not already ask for the answer. Adding "fix" is the
    # one term the query implies and does not say.
    if normalized.looks_like_problem and not normalized.has_solution_word:
        add(f"{normalized.text} fix", "troubleshooting")

    # A quoted phrase is the user being precise. Searching it alone finds the
    # pages where it is the subject rather than an aside.
    for phrase in normalized.phrases[:1]:
        add(f'"{phrase}"', "phrase")

    # A long or conversational query, reduced to its content words. This is
    # the variation that helps a reference source, where "what is the global
    # interpreter lock in python" and "global interpreter lock python" are not
    # equally good queries.
    core = " ".join(normalized.terms)
    if len(normalized.terms) >= 3 and core.lower() != normalized.text.lower():
        add(core, "core")

    return QueryPlan(normalized, variants)


def plan_for(normalized: NormalizedQuery, deep: bool) -> QueryPlan:
    return plan_deep(normalized) if deep else plan_web(normalized)
