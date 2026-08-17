"""Input normalization — the first stage of the pipeline.

Speech recognition and typing produce different noise. Normalizing both into
one canonical form before routing means the deterministic resolver's patterns
only have to be written once, and it is what lets the fast path handle most
commands without waking the model.

Normalization is *lexical only*. It never decides what a command means.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

# Spoken numbers that appear in durations and dates.
_NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
}

# Recognisers commonly split or mangle these.
_PHRASE_FIXES = {
    r"\bto do\b": "todo",
    r"\bto-do\b": "todo",
    r"\bhigh priority\b": "high-priority",
    r"\blow priority\b": "low-priority",
    r"\bweb site\b": "website",
    r"\be mail\b": "email",
}

_FILLERS = re.compile(
    r"\b(?:um+|uh+|er+|hmm+|like|you know|i mean|please|kindly)\b", re.IGNORECASE
)

_PUNCT_SPACING = re.compile(r"\s+([,.;:!?])")
_WHITESPACE = re.compile(r"\s+")

_WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}

# "at 5 pm", "at 5:30pm", "at 17:00"
_TIME = re.compile(
    r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", re.IGNORECASE
)


def normalize(text: str) -> str:
    """Canonicalise raw input for pattern matching.

    Lowercased, filler-free, single-spaced. The *original* text is kept
    alongside so entity values (a task title, say) can be extracted with their
    real capitalisation.
    """
    if not text:
        return ""

    result = text.strip().lower()
    result = _FILLERS.sub(" ", result)

    for pattern, replacement in _PHRASE_FIXES.items():
        result = re.sub(pattern, replacement, result)

    result = _PUNCT_SPACING.sub(r"\1", result)
    result = result.strip(" .!?,")
    return _WHITESPACE.sub(" ", result).strip()


def expand_number_words(text: str) -> str:
    """Turn spoken numbers into digits ("five" -> "5")."""
    def replace(match: re.Match[str]) -> str:
        return str(_NUMBER_WORDS[match.group(0).lower()])

    pattern = r"\b(" + "|".join(_NUMBER_WORDS) + r")\b"
    return re.sub(pattern, replace, text, flags=re.IGNORECASE)


def resolve_relative_date(phrase: str, today: date | None = None) -> str | None:
    """Turn a spoken date phrase into ``YYYY-MM-DD``.

    Returns ``None`` when the phrase carries no date, which the caller treats
    as "not specified" — never as "today". Guessing a date the user did not say
    is how a task silently lands on the wrong day.
    """
    if not phrase:
        return None

    reference = today or date.today()
    text = phrase.lower().strip()

    if "today" in text or "tonight" in text:
        return reference.isoformat()
    if "tomorrow" in text:
        return (reference + timedelta(days=1)).isoformat()
    if "yesterday" in text:
        return (reference - timedelta(days=1)).isoformat()
    if "day after tomorrow" in text:
        return (reference + timedelta(days=2)).isoformat()

    # "next monday" / "on friday" — the coming occurrence.
    for name, index in _WEEKDAYS.items():
        if name not in text:
            continue
        delta = (index - reference.weekday()) % 7
        if delta == 0 or "next" in text:
            delta = delta or 7
        return (reference + timedelta(days=delta)).isoformat()

    if "next week" in text:
        return (reference + timedelta(days=7)).isoformat()

    # "in 3 days" / "in 2 weeks"
    match = re.search(r"\bin (\d+) (day|days|week|weeks)\b", text)
    if match:
        amount = int(match.group(1))
        days = amount * (7 if match.group(2).startswith("week") else 1)
        return (reference + timedelta(days=days)).isoformat()

    # Explicit ISO or slashed dates already present.
    match = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if match:
        return match.group(0)

    match = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text)
    if match:
        day, month, year = match.groups()
        try:
            return date(int(year), int(month), int(day)).isoformat()
        except ValueError:
            return None

    # "on 12 march" / "march 12"
    for fmt in ("%d %B", "%B %d", "%d %b", "%b %d"):
        for candidate in re.findall(r"\b[a-z]+ \d{1,2}\b|\b\d{1,2} [a-z]+\b", text):
            try:
                parsed = datetime.strptime(candidate, fmt)
            except ValueError:
                continue
            resolved = parsed.replace(year=reference.year).date()
            if resolved < reference:
                resolved = resolved.replace(year=reference.year + 1)
            return resolved.isoformat()

    return None


def resolve_time(phrase: str) -> str | None:
    """Extract a ``HH:MM`` time from a phrase, or ``None``."""
    if not phrase:
        return None

    text = expand_number_words(phrase.lower())

    if "noon" in text:
        return "12:00"
    if "midnight" in text:
        return "00:00"

    match = _TIME.search(text)
    if not match:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2) or 0)
    meridiem = match.group(3)

    if meridiem == "pm" and hour < 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    elif meridiem is None and hour <= 7:
        # "at 5" in a workday assistant means the afternoon far more often
        # than 5am. Only applied when no am/pm was spoken at all.
        hour += 12

    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def recover_case(value: str, raw: str) -> str:
    """Restore the user's original capitalisation for an extracted value.

    Matching happens against lowercased text, so a captured title arrives as
    "infrastructure migration" even though the user typed "Infrastructure
    Migration". Locating the value case-insensitively in the raw input and
    returning that slice gives the real casing back.

    Falls back to `value` unchanged when the span cannot be found — which
    happens when normalization removed a filler word from the middle of it.
    """
    if not value or not raw:
        return value

    index = raw.lower().find(value.lower())
    if index >= 0:
        return raw[index : index + len(value)]

    # Word-by-word recovery for values whose span was altered: keep the
    # normalized word order, but take each word's casing from the raw input
    # where it appears.
    raw_words = {word.lower(): word for word in re.findall(r"[\w'-]+", raw)}
    recovered = [raw_words.get(word.lower(), word) for word in value.split(" ")]
    return " ".join(recovered)


def strip_leading_politeness(text: str) -> str:
    """Remove wake words and address forms from the front of a command."""
    return re.sub(
        r"^(?:hey |hi |hello |ok |okay )?(?:titan|stc|assistant)?[,\s]*"
        r"(?:can you |could you |would you |please )?",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    ).strip()
