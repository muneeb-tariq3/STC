"""Natural date and time, resolved locally.

The model must never be asked to do arithmetic on dates. It is bad at it, it is
slow at it, and it has no reliable idea what today is — the one fact the whole
calculation depends on. Everything in this module runs in microseconds and is
exactly reproducible, which is the opposite of what a 1.5B model offers for the
same question.

`commands.normalizer` already resolves the common cases and is unchanged; this
extends the coverage to the phrasings it drops on the floor, and returns a
*structured* result rather than two independent strings:

    "tomorrow morning"      -> date=+1, time=09:00, both explicit
    "in 2 hours"            -> date/time from the clock, not the calendar
    "after 30 minutes"      -> same
    "friday afternoon"      -> next Friday, 14:00
    "tonight"               -> today, 20:00
    "next monday at 9"      -> the Monday after this one, 09:00

The distinction that matters is **explicit versus implied**. "Tomorrow" carries
no time, and defaulting it to 09:00 silently invents a commitment the user did
not make. So `TemporalMatch.time_explicit` is false there, and the caller
decides whether a default is appropriate for the action it is building. A task
due date does not need a time; a calendar event does, and should ask.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from stc.commands.normalizer import expand_number_words

WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2, "thursday": 3, "thu": 3, "thurs": 3,
    "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}

# Parts of the day, and the hour STC treats each as meaning. These are
# conventions, not facts, so they are stated in one place where they can be
# argued with rather than scattered through regexes.
DAY_PARTS = {
    "morning": time(9, 0),
    "midday": time(12, 0),
    "noon": time(12, 0),
    "lunchtime": time(12, 30),
    "afternoon": time(14, 0),
    "evening": time(18, 0),
    "tonight": time(20, 0),
    "night": time(20, 0),
    "midnight": time(0, 0),
}

MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}

_RELATIVE_OFFSET = re.compile(
    r"\b(?:in|after|within)\s+(\d+)\s*(minute|minutes|min|mins|hour|hours|hr|hrs|"
    r"day|days|week|weeks|month|months)\b"
)
_CLOCK = re.compile(
    r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\b", re.IGNORECASE
)
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_SLASHED = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b")
_DAY_MONTH = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\b", re.IGNORECASE
)
_MONTH_DAY = re.compile(
    r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b", re.IGNORECASE
)

# Words that make a bare number a time rather than a quantity. Without this,
# "add 3 tasks" would set a due time of 3 o'clock.
_TIME_CONTEXT = re.compile(
    r"\b(?:at|by|before|after|around|from|until|till)\s*$", re.IGNORECASE
)

# The clock pattern optionally swallows the anchoring word itself, so the
# anchor has to be looked for at the start of the match as well as before it.
# Without this, "at 17:00" read as unanchored and was discarded as a quantity.
_LEADING_TIME_WORD = re.compile(r"(?:at|by|around)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class TemporalMatch:
    """A resolved date and/or time, and what the text actually committed to."""

    date: str = ""
    """ISO ``YYYY-MM-DD``, or empty when the text carried no date."""

    time: str = ""
    """``HH:MM`` in 24-hour form, or empty."""

    date_explicit: bool = False
    time_explicit: bool = False
    """False when the value was inferred rather than stated. "Tomorrow
    morning" states a date and implies 09:00; "in two hours" states both."""

    matched_text: str = ""
    """The span consumed, so the caller can remove it from a title."""

    confidence: float = 0.0

    @property
    def found(self) -> bool:
        return bool(self.date or self.time)

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {}
        if self.date:
            payload["date"] = self.date
        if self.time:
            payload["time"] = self.time
        return payload

    def as_datetime(self) -> datetime | None:
        """One canonical datetime, when both halves are known."""
        if not self.date:
            return None
        hour, minute = (int(p) for p in self.time.split(":")) if self.time else (0, 0)
        parsed = date.fromisoformat(self.date)
        return datetime(parsed.year, parsed.month, parsed.day, hour, minute)


def _weekday_target(name: str, reference: date, *, next_week: bool) -> date:
    """The date of a named weekday.

    Two readings, and the qualifier picks between them:

    * bare ("on friday") -- the *coming* one, today excluded. Said on a
      Thursday, "friday" is tomorrow.
    * "next friday" -- that weekday in the following calendar week, counting
      weeks as Monday-to-Sunday. Said on Thursday 20 August, "next monday" is
      the 24th, not the 31st: the 24th is already in next week, and adding
      another seven days lands a fortnight out.
    """
    index = WEEKDAYS[name]
    if next_week:
        next_monday = reference + timedelta(days=7 - reference.weekday())
        return next_monday + timedelta(days=index)
    delta = (index - reference.weekday()) % 7
    return reference + timedelta(days=delta or 7)


def parse(text: str, *, now: datetime | None = None) -> TemporalMatch:
    """Extract the first date/time expression in `text`.

    Returns an empty match rather than guessing. "Not specified" and "today"
    are different answers, and conflating them is how a task lands on the
    wrong day without anybody typing a date.
    """
    if not text or not text.strip():
        return TemporalMatch()

    reference = now or datetime.now()
    today = reference.date()
    lowered = expand_number_words(text.lower())

    # --- relative offsets: "in 2 hours", "after 30 minutes" ------------------
    offset = _RELATIVE_OFFSET.search(lowered)
    if offset:
        amount = int(offset.group(1))
        unit = offset.group(2)
        if unit.startswith(("minute", "min")):
            target = reference + timedelta(minutes=amount)
        elif unit.startswith(("hour", "hr")):
            target = reference + timedelta(hours=amount)
        elif unit.startswith("day"):
            target = reference + timedelta(days=amount)
        elif unit.startswith("week"):
            target = reference + timedelta(weeks=amount)
        else:
            target = reference + timedelta(days=amount * 30)

        # A day-or-longer offset carries no time of day; an hour-or-shorter one
        # is a clock instruction and carries both.
        clock_bearing = unit.startswith(("minute", "min", "hour", "hr"))
        return TemporalMatch(
            date=target.date().isoformat(),
            time=target.strftime("%H:%M") if clock_bearing else "",
            date_explicit=True,
            time_explicit=clock_bearing,
            matched_text=offset.group(0),
            confidence=0.97,
        )

    resolved_date = ""
    date_span = ""
    explicit_date = False

    # --- named days ----------------------------------------------------------
    if re.search(r"\bday after tomorrow\b", lowered):
        resolved_date, date_span, explicit_date = (
            (today + timedelta(days=2)).isoformat(), "day after tomorrow", True
        )
    elif re.search(r"\btomorrow\b", lowered):
        resolved_date, date_span, explicit_date = (
            (today + timedelta(days=1)).isoformat(), "tomorrow", True
        )
    elif re.search(r"\b(?:today|tonight|this evening|this afternoon|this morning)\b", lowered):
        resolved_date, explicit_date = today.isoformat(), True
        date_span = re.search(
            r"\b(?:today|tonight|this evening|this afternoon|this morning)\b", lowered
        ).group(0)
    elif re.search(r"\byesterday\b", lowered):
        resolved_date, date_span, explicit_date = (
            (today - timedelta(days=1)).isoformat(), "yesterday", True
        )
    elif re.search(r"\bnext week\b", lowered):
        resolved_date, date_span, explicit_date = (
            (today + timedelta(days=7)).isoformat(), "next week", True
        )
    elif re.search(r"\bnext month\b", lowered):
        resolved_date, date_span, explicit_date = (
            (today + timedelta(days=30)).isoformat(), "next month", True
        )
    else:
        weekday = re.search(
            r"\b(this|next|on)?\s*(" + "|".join(WEEKDAYS) + r")\b", lowered
        )
        if weekday:
            qualifier = (weekday.group(1) or "").strip()
            target = _weekday_target(
                weekday.group(2), today, next_week=qualifier == "next"
            )
            resolved_date, date_span, explicit_date = (
                target.isoformat(), weekday.group(0).strip(), True
            )

    # --- absolute dates ------------------------------------------------------
    if not resolved_date:
        iso = _ISO_DATE.search(lowered)
        if iso:
            try:
                resolved_date = date(
                    int(iso.group(1)), int(iso.group(2)), int(iso.group(3))
                ).isoformat()
                date_span, explicit_date = iso.group(0), True
            except ValueError:
                pass

    if not resolved_date:
        slashed = _SLASHED.search(lowered)
        if slashed:
            day, month, year = (int(g) for g in slashed.groups())
            year += 2000 if year < 100 else 0
            # Day-first: STC is a UK-English product and the design's dates are
            # day-first throughout. An ambiguous 03/04 resolves to 3 April.
            try:
                resolved_date = date(year, month, day).isoformat()
                date_span, explicit_date = slashed.group(0), True
            except ValueError:
                pass

    if not resolved_date:
        for pattern, day_first in ((_DAY_MONTH, True), (_MONTH_DAY, False)):
            match = pattern.search(lowered)
            if not match:
                continue
            day = int(match.group(1 if day_first else 2))
            month = MONTHS[match.group(2 if day_first else 1).lower()]
            try:
                candidate = date(today.year, month, day)
            except ValueError:
                continue
            if candidate < today:
                candidate = candidate.replace(year=today.year + 1)
            resolved_date, date_span, explicit_date = (
                candidate.isoformat(), match.group(0), True
            )
            break

    # --- time of day ---------------------------------------------------------
    resolved_time = ""
    time_span = ""
    explicit_time = False

    clock = _find_clock(lowered)
    if clock:
        resolved_time, time_span = clock
        explicit_time = True
    else:
        for part, when in DAY_PARTS.items():
            if re.search(rf"\b{part}\b", lowered):
                resolved_time, time_span = when.strftime("%H:%M"), part
                # Implied: "morning" is a part of the day, not a clock reading.
                explicit_time = False
                break

    if not resolved_date and not resolved_time:
        return TemporalMatch()

    matched = " ".join(part for part in (date_span, time_span) if part).strip()
    return TemporalMatch(
        date=resolved_date,
        time=resolved_time,
        date_explicit=explicit_date,
        time_explicit=explicit_time,
        matched_text=matched,
        confidence=0.95 if (explicit_date or explicit_time) else 0.8,
    )


def _find_clock(text: str) -> tuple[str, str] | None:
    """Locate a clock time, rejecting numbers that are quantities."""
    if re.search(r"\bnoon\b", text):
        return "12:00", "noon"
    if re.search(r"\bmidnight\b", text):
        return "00:00", "midnight"

    for match in _CLOCK.finditer(text):
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        meridiem = (match.group(3) or "").replace(".", "").lower()
        has_minutes = match.group(2) is not None

        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            continue

        # The pattern optionally eats the "at" itself, so the anchor has to be
        # looked for in both places. Checking only the preceding text made
        # "at 17:00" unanchored, and the hour>12 guard below then discarded it
        # -- a clock reading rejected for being a clock reading.
        preceding = text[: match.start()]
        anchored = bool(_TIME_CONTEXT.search(preceding)) or bool(
            _LEADING_TIME_WORD.match(match.group(0))
        )

        # A bare number with no "at", no colon and no am/pm is a quantity --
        # "add 3 tasks" must not become a 3 o'clock deadline.
        if not (anchored or has_minutes or meridiem):
            continue

        if meridiem == "pm" and hour < 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        elif not meridiem and hour <= 7:
            # "at 5" in a workday assistant is the afternoon far more often
            # than dawn. Only applied when no meridiem was given at all.
            hour += 12

        return f"{hour:02d}:{minute:02d}", match.group(0).strip()
    return None


def strip_temporal(text: str, match: TemporalMatch) -> str:
    """Remove the date/time span from a sentence.

    So "add a task to call the supplier tomorrow at 5" yields the title "call
    the supplier" rather than "call the supplier tomorrow at 5". Removing what
    was understood is what stops it being stored twice.
    """
    if not match.found or not match.matched_text:
        return text.strip()

    result = text
    for token in match.matched_text.split(" "):
        if not token:
            continue
        result = re.sub(
            rf"\s*\b{re.escape(token)}\b", " ", result, flags=re.IGNORECASE
        )
    # Prepositions orphaned by the removal.
    result = re.sub(r"\s+(?:at|on|by|in|for)\s*$", "", result.strip(), flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", result).strip(" ,.-")
