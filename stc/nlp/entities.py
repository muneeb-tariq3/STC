"""Slot extraction, done locally.

Everything the model does not have to be told, it should not be told. A 1.5B
model on two cores costs roughly ten tokens a second; a regular expression
costs nothing and cannot hallucinate a priority level that was never spoken.
So the pipeline extracts what it can before deciding whether to escalate, and
when it does escalate it hands the model a shorter question.

What is extracted here, in the order it is attempted:

    quoted text     -> the title, verbatim, because the user delimited it
    date / time     -> `temporal`, which is exact
    priority        -> a closed vocabulary
    status          -> a closed vocabulary
    project / tags  -> "for <project>", "#tag", "in <project>"
    target          -> application, file, folder or URL, by shape
    title           -> whatever survives after the rest is removed

The last one is the important one and the reason for the order. A title is not
recognised, it is *what is left over* — so every slot removed first is a slot
that cannot end up embedded in the title. "add a task to call the supplier
tomorrow at 5 for the Acme project" leaves "call the supplier", which is what
the user would have typed into a form.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from stc.nlp import temporal
from stc.nlp.text import NormalizedText

PRIORITIES = {
    "urgent": "high", "asap": "high", "critical": "high", "important": "high",
    "high": "high", "high-priority": "high", "top": "high",
    "normal": "normal", "medium": "normal", "standard": "normal",
    "low": "low", "low-priority": "low", "minor": "low", "whenever": "low",
}

STATUSES = {
    "todo": "todo", "to-do": "todo", "pending": "todo", "open": "todo",
    "doing": "in_progress", "in progress": "in_progress", "started": "in_progress",
    "active": "in_progress", "working on": "in_progress",
    "done": "done", "complete": "done", "completed": "done", "finished": "done",
    "blocked": "blocked", "stuck": "blocked", "waiting": "blocked",
}

_PRIORITY_PHRASE = re.compile(
    r"\b(?:priority\s+(?:is\s+|of\s+)?)?(" + "|".join(
        sorted(PRIORITIES, key=len, reverse=True)
    ).replace(" ", r"\s+") + r")\s*(?:priority)?\b",
    re.IGNORECASE,
)
_STATUS_PHRASE = re.compile(
    r"\b(?:status\s+(?:is\s+)?|mark(?:ed)?\s+as\s+|set\s+to\s+)("
    + "|".join(sorted(STATUSES, key=len, reverse=True)).replace(" ", r"\s+")
    + r")\b",
    re.IGNORECASE,
)
# "to" is deliberately absent from the preposition list, and the capture
# refuses to span another preposition. Both guards address the same failure:
# in "add a task to call the supplier for the Website Refresh project" the
# only "project" is at the end, so a permissive pattern started at "to" and
# captured the entire sentence as the project name.
_PROJECT_PHRASE = re.compile(
    r"\b(?:for|in|under)\s+(?:the\s+)?(?:project\s+)?"
    r"((?:(?!\b(?:for|in|under|to|at|on|by)\b)[\w\-'])"
    r"(?:(?!\b(?:for|in|under|to|at|on|by)\b)[\w \-']){0,58}?)"
    r"\s*(?:project)\b",
    re.IGNORECASE,
)
_PROJECT_NAMED = re.compile(
    r"\bproject\s+(?:called\s+|named\s+)?([\w][\w \-']{1,60})$", re.IGNORECASE
)
_TAG = re.compile(r"#(\w[\w-]{0,30})")
_URL = re.compile(r"\b(?:https?://\S+|www\.\S+)")
_PATH = re.compile(r"\b(?:[a-zA-Z]:\\[^\s\"]*|\\\\[^\s\"]+|%\w+%[^\s\"]*)")
_FILENAME = re.compile(r"\b([\w][\w \-]{0,60}\.[a-zA-Z0-9]{1,6})\b(?!\w)")

# Verb scaffolding that precedes a title and is never part of it.
_TITLE_LEAD = re.compile(
    # Every alternative requires the whitespace that follows it. Without that,
    # the optional article matched the "a" of "add" and the title of "add a
    # note about the client call" came out as "dd a note about the client
    # call" -- a bug invisible in every test whose verb did not start with a
    # vowel.
    r"^(?:(?:a|an|the)\s+)?"
    r"(?:new\s+)?"
    r"(?:(?:task|todo|item|reminder|note|project|event|meeting|appointment)\s+)?"
    r"(?:(?:called|named|titled|to|that|which|for|about|saying)\s+)?",
    re.IGNORECASE,
)
_TRAILING_NOISE = re.compile(
    r"\s*(?:for\s+me|please|thanks|thank you|as well|too)\s*$", re.IGNORECASE
)


@dataclass(slots=True)
class Extraction:
    """Slots found locally, and the text that remains unaccounted for."""

    entities: dict[str, Any] = field(default_factory=dict)
    remainder: str = ""
    """What is left after every recognised slot was removed. Becomes the title
    for creation actions, and is what the model is asked about otherwise."""

    consumed: list[str] = field(default_factory=list)
    """Which slot names were filled locally. The model prompt lists these as
    already known, so it neither re-guesses nor contradicts them."""

    confidence: float = 1.0

    def merge(self, other: dict[str, Any]) -> None:
        """Add slots that are not already present.

        Local extraction wins over anything merged in later — including the
        model. A regex that found "2026-08-21" is not improved by a language
        model's opinion about what "tomorrow" means.
        """
        for key, value in other.items():
            if key not in self.entities and value not in (None, "", []):
                self.entities[key] = value


def _first_quoted(normalized: NormalizedText) -> str:
    """A quoted span, if the user delimited a title themselves.

    Explicit quoting is the strongest possible signal about where a title
    starts and ends, so it short-circuits the leftover-text heuristic entirely.
    """
    for span in normalized.spans:
        stripped = span.strip()
        if len(stripped) >= 2 and stripped[0] in "\"“'" and stripped[-1] in "\"”'":
            return stripped[1:-1].strip()
    return ""


def extract(
    normalized: NormalizedText,
    *,
    now: datetime | None = None,
    known_projects: list[str] | None = None,
) -> Extraction:
    """Pull every slot that can be resolved without a model."""
    result = Extraction()
    working = normalized.text
    if not working:
        return result

    # --- date and time -------------------------------------------------------
    when = temporal.parse(normalized.restore(working), now=now)
    if when.found:
        if when.date:
            result.entities["date"] = when.date
            result.consumed.append("date")
        if when.time:
            result.entities["time"] = when.time
            result.consumed.append("time")
        working = temporal.strip_temporal(working, when)

    # --- priority ------------------------------------------------------------
    priority = _PRIORITY_PHRASE.search(working)
    if priority:
        word = priority.group(1).lower().strip()
        # "high" alone is only a priority when the sentence is about one --
        # otherwise "high street" becomes a priority level.
        contextual = bool(
            re.search(r"\bpriority\b", working, re.IGNORECASE)
        ) or word in {"urgent", "asap", "critical"}
        if contextual:
            result.entities["priority"] = PRIORITIES[word]
            result.consumed.append("priority")
            working = working.replace(priority.group(0), " ")

    # --- status --------------------------------------------------------------
    status = _STATUS_PHRASE.search(working)
    if status:
        result.entities["status"] = STATUSES[status.group(1).lower().strip()]
        result.consumed.append("status")
        working = working.replace(status.group(0), " ")

    # --- tags ----------------------------------------------------------------
    tags = _TAG.findall(working)
    if tags:
        result.entities["tags"] = tags
        result.consumed.append("tags")
        working = _TAG.sub(" ", working)

    # --- project -------------------------------------------------------------
    project = _PROJECT_PHRASE.search(working) or _PROJECT_NAMED.search(working)
    if project:
        name = project.group(1).strip()
        if known_projects:
            from stc.nlp.fuzzy import suggest

            match = suggest(name, known_projects)
            if match is not None:
                name = match.value
        result.entities["project"] = name
        result.consumed.append("project")
        working = working.replace(project.group(0), " ")

    # --- targets by shape ----------------------------------------------------
    restored = normalized.restore(working)
    url = _URL.search(restored)
    if url:
        result.entities["url"] = url.group(0)
        result.consumed.append("url")
        working = working.replace(url.group(0), " ")
    else:
        path = _PATH.search(restored)
        if path:
            result.entities["path"] = path.group(0)
            result.consumed.append("path")
        else:
            filename = _FILENAME.search(restored)
            if filename:
                result.entities["filename"] = filename.group(1)
                result.consumed.append("filename")

    # --- the title is the leftover -------------------------------------------
    quoted = _first_quoted(normalized)
    if quoted:
        result.entities["title"] = quoted
        result.consumed.append("title")
        result.remainder = quoted
        return result

    remainder = normalized.restore(working)
    remainder = _TITLE_LEAD.sub("", remainder, count=1)
    remainder = _TRAILING_NOISE.sub("", remainder)
    result.remainder = re.sub(r"\s+", " ", remainder).strip(" ,.-")
    return result


def title_from(extraction: Extraction, raw: str) -> str:
    """The best available title, with the user's own capitalisation.

    Casing comes from the raw input because everything upstream ran on
    lowercased text — a project called "Infrastructure Migration" must not be
    stored as "infrastructure migration".
    """
    candidate = extraction.entities.get("title") or extraction.remainder
    if not candidate:
        return ""
    from stc.commands.normalizer import recover_case

    return recover_case(str(candidate), raw)
