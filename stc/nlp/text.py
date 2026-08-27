"""Text normalization that does not destroy what it normalizes.

`commands.normalizer.normalize` is the older, lexical-only pass: lowercase,
strip fillers, collapse whitespace. It is still the input to the deterministic
rules and is not replaced. What it cannot do is normalize aggressively, because
everything it touches is also the text an entity gets extracted from — lowercase
a sentence and the project called "Infrastructure Migration" is gone.

This module makes aggressive normalization safe by *protecting* the spans that
carry meaning before touching anything else:

    Remind me to email "Q3 Board Deck" to bob@acme.com tomorrow at 5
    →  remind me to email ⟦0⟧ to ⟦1⟧ tomorrow at 5      (normalized)
    →  the placeholders are restored verbatim afterwards

Quoted text, URLs, email addresses, Windows paths, filenames, times and ISO
dates all survive byte-for-byte. Everything between them can be lowercased,
de-duplicated and stripped of politeness without risk.

The order of operations is the whole design, and it is the part most easily
got wrong: protect, then normalize, then restore. Normalizing first and hoping
to repair the damage afterwards is what `recover_case` has to do for the older
path, and it fails exactly when a filler word was removed from the middle of a
title.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# --- protected spans ---------------------------------------------------------
# Order matters: quotes first, so a URL inside quotes is captured once, as a
# quote, rather than twice and overlapping.
_PROTECTED = (
    # "..." and '...' and curly quotes
    re.compile(r"[\"“]([^\"”]{1,200})[\"”]"),
    # Single quotes only when they stand outside a word. Without the
    # guards this matched from the apostrophe of one contraction to the
    # apostrophe of the next -- "don't don't" protected "t don" as a
    # quoted title, and the contraction expander then never saw it.
    re.compile(r"(?<![\w])'([^']{2,200})'(?![\w])"),
    # URLs and emails
    re.compile(r"\bhttps?://\S+"),
    re.compile(r"\bwww\.\S+"),
    re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"),
    # Windows paths, UNC paths, and environment-style roots
    re.compile(r"\b[a-zA-Z]:\\[^\s\"]*"),
    re.compile(r"\\\\[^\s\"]+"),
    re.compile(r"%\w+%[^\s\"]*"),
    # Filenames with a recognisable extension
    re.compile(r"\b[\w][\w \-]{0,60}\.[a-zA-Z0-9]{1,6}\b(?!\w)"),
    # Clock times and ISO dates — normalization must not reflow these
    re.compile(r"\b\d{1,2}:\d{2}\s*(?:am|pm)?\b", re.IGNORECASE),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
)

_PLACEHOLDER = "⟦{}⟧"
_PLACEHOLDER_RE = re.compile(r"⟦(\d+)⟧")

# --- contractions ------------------------------------------------------------
# Expanded rather than stripped: "don't" and "do not" must reach the rules as
# the same thing, and "cant" (a real typo for "can't") must not become "cat"
# under the fuzzy matcher later.
_CONTRACTIONS = {
    "won't": "will not", "can't": "cannot", "cant": "cannot",
    "let's": "let us", "lets": "let us",
    "it's": "it is", "that's": "that is", "what's": "what is",
    "there's": "there is", "here's": "here is", "who's": "who is",
    "i'd": "i would", "i'm": "i am", "i've": "i have", "i'll": "i will",
    "wanna": "want to", "gonna": "going to", "gotta": "got to",
    "pls": "please", "plz": "please", "thx": "thanks", "u": "you",
}

_SUFFIX_CONTRACTIONS = {
    "n't": " not", "'re": " are", "'ve": " have", "'ll": " will",
    "'d": " would", "'m": " am",
}
"""Endings, not words, and kept in their own table because the distinction is
load-bearing.

These were once mixed into the table above and split by "does it start with an
apostrophe" -- which quietly excluded `n't`, the most common of the lot, and
treated it as a whole word. `\bn't\b` matches nothing inside "don't", so
every negated contraction passed through unexpanded and the rules never saw
"do not"."""

# --- conversational scaffolding ----------------------------------------------
# Removed because it is never load-bearing for an instruction. Politeness at
# the *front* of a sentence is handled by `strip_leading_politeness`; this is
# for the same words appearing mid-sentence.
_FILLERS = re.compile(
    r"\b(?:um+|uh+|erm+|hmm+|ah+|oh+|well|actually|basically|literally|"
    r"just|really|very|sort of|kind of|you know|i mean|if you (?:can|could|don't mind)|"
    r"for me|please|kindly|thanks|thank you|would you mind)\b",
    re.IGNORECASE,
)

# "open open chrome", "the the report" — recognisers and fast typists both.
_REPEATED_WORD = re.compile(r"\b(\w+)(\s+\1\b)+", re.IGNORECASE)

# Politeness/indirection wrappers that precede a real instruction. Matched only
# at the start, and only as a whole prefix, so "can you" inside a question the
# user genuinely asked ("what can you do") is untouched.
_LEADING_WRAPPERS = re.compile(
    r"^(?:(?:hey|hi|hello|ok|okay|yo)\b[,\s]*)?"
    r"(?:(?:titan|titan controls|stc|assistant)\b[,\s]*)?"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?"
    r"|(?:i\s+(?:want|need|would like)\s+(?:you\s+)?to\s+)"
    r"|(?:please\s+)"
    r"|(?:let us\s+)"
    r")*",
    re.IGNORECASE,
)

_MULTI_PUNCT = re.compile(r"([,.;:!?])\1+")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")
_WHITESPACE = re.compile(r"\s+")


@dataclass(slots=True)
class NormalizedText:
    """The result of one normalization pass, and everything needed to undo it."""

    text: str
    """Normalized, with protected spans still standing as placeholders."""

    raw: str
    spans: list[str] = field(default_factory=list)
    """Protected substrings, indexed by placeholder number."""

    removed_fillers: bool = False

    def restore(self, value: str | None = None) -> str:
        """Put the protected spans back into `value` (default: the whole text)."""
        target = self.text if value is None else value

        def replace(match: re.Match[str]) -> str:
            index = int(match.group(1))
            return self.spans[index] if index < len(self.spans) else match.group(0)

        return _PLACEHOLDER_RE.sub(replace, target).strip()

    @property
    def plain(self) -> str:
        """Normalized text with the protected spans restored in place."""
        return self.restore()

    def span(self, index: int) -> str:
        return self.spans[index] if 0 <= index < len(self.spans) else ""


def protect(text: str) -> tuple[str, list[str]]:
    """Replace meaning-carrying spans with placeholders.

    Returns the masked text and the spans, in placeholder order. Overlapping
    matches are resolved by taking the first pattern that claims a region,
    which is why the pattern order above is deliberate rather than incidental.
    """
    spans: list[str] = []
    claimed: list[tuple[int, int]] = []

    def overlaps(start: int, end: int) -> bool:
        return any(start < c_end and end > c_start for c_start, c_end in claimed)

    # Collect first, substitute once, so indices stay valid while scanning.
    found: list[tuple[int, int, str]] = []
    for pattern in _PROTECTED:
        for match in pattern.finditer(text):
            start, end = match.span()
            if overlaps(start, end):
                continue
            claimed.append((start, end))
            found.append((start, end, match.group(0)))

    if not found:
        return text, spans

    found.sort(key=lambda item: item[0])
    out: list[str] = []
    cursor = 0
    for start, end, value in found:
        out.append(text[cursor:start])
        out.append(_PLACEHOLDER.format(len(spans)))
        spans.append(value)
        cursor = end
    out.append(text[cursor:])
    return "".join(out), spans


def expand_contractions(text: str) -> str:
    """Expand contractions and the handful of chat abbreviations worth fixing.

    Whole words first, then endings. The order matters: "won't" has to become
    "will not" before the `n't` rule gets a chance to turn it into "wo not".
    """
    result = text
    for source, target in _CONTRACTIONS.items():
        result = re.sub(rf"\b{re.escape(source)}\b", target, result, flags=re.IGNORECASE)
    for source, target in _SUFFIX_CONTRACTIONS.items():
        result = re.sub(rf"{re.escape(source)}\b", target, result, flags=re.IGNORECASE)
    return _WHITESPACE.sub(" ", result)


def normalize(text: str, *, drop_fillers: bool = True) -> NormalizedText:
    """Full normalization with protected spans.

    `drop_fillers=False` keeps conversational words, which is what the chat
    path wants when it is deciding whether a message is a question rather than
    an instruction — "well, what should I do" reads differently from "what
    should I do", and only one of them is worth a model call.
    """
    if not text or not text.strip():
        return NormalizedText(text="", raw=text or "")

    masked, spans = protect(text.strip())
    result = masked.lower()
    result = expand_contractions(result)
    result = _LEADING_WRAPPERS.sub("", result, count=1)

    removed = False
    if drop_fillers:
        before = result
        result = _FILLERS.sub(" ", result)
        removed = result != before

    result = _REPEATED_WORD.sub(r"\1", result)
    result = _MULTI_PUNCT.sub(r"\1", result)
    result = _SPACE_BEFORE_PUNCT.sub(r"\1", result)
    result = _WHITESPACE.sub(" ", result).strip(" .!?,;:")

    return NormalizedText(
        text=result, raw=text, spans=spans, removed_fillers=removed
    )


def tokens(text: str) -> list[str]:
    """Word tokens, placeholders excluded. For keyword and fuzzy matching."""
    stripped = _PLACEHOLDER_RE.sub(" ", text)
    return re.findall(r"[a-z0-9][a-z0-9'-]*", stripped.lower())
