"""Deterministic intent resolution — the fast path.

Most of what people say to STC is formulaic: "open chrome", "new task call the
bank", "go to projects". Handling those with ordered regular expressions is
faster, more predictable and vastly cheaper than a 4-billion-parameter model,
and it works when the model is not loaded at all.

The resolver **abstains** rather than guesses. Returning ``None`` is a normal
outcome and the signal that escalating to the SLM is worthwhile. A resolver
that guesses would be worse than no resolver, because a wrong deterministic
answer never gets a second opinion.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from stc.commands.intent import Intent
from stc.commands.normalizer import (
    recover_case,
    resolve_relative_date,
    resolve_time,
    strip_leading_politeness,
)
from stc.commands.vocabulary import Action
from stc.models.command import CommandSource

# Pages NAVIGATE may target. Keeping this here (rather than free text) means a
# misheard page name fails closed instead of navigating somewhere arbitrary.
NAVIGATION_TARGETS: dict[str, str] = {
    "home": "dashboard",
    "dashboard": "dashboard",
    "overview": "dashboard",
    "assistant": "assistant",
    "ai": "assistant",
    "web search": "assistant",
    "commands": "commands",
    "command list": "commands",
    "assistant guide": "commands",
    "help": "commands",
    "applications": "applications",
    "apps": "applications",
    "app control": "applications",
    "projects": "projects",
    "project hub": "projects",
    "projects hub": "projects",
    "tasks": "tasks",
    "my tasks": "tasks",
    "calendar": "calendar",
    "schedule": "calendar",
    "operations": "operations",
    "operations center": "operations",
    "resources": "resources",
    "notes": "notes",
    "activity": "activity",
    "notifications": "notifications",
    "settings": "settings",
    "preferences": "settings",
    "search": "search",
}

_PRIORITIES = {
    "urgent": "urgent", "critical": "urgent", "asap": "urgent",
    "high-priority": "high", "high": "high", "important": "high",
    "normal": "normal", "medium": "normal",
    "low-priority": "low", "low": "low", "minor": "low",
}


@dataclass(frozen=True, slots=True)
class Rule:
    """One deterministic pattern.

    `extract` receives the regex match and returns the entity dict, or ``None``
    to decline — which lets a rule match structurally but still abstain when
    the captured text turns out to be unusable.
    """

    action: Action
    pattern: re.Pattern[str]
    extract: Callable[[re.Match[str]], dict[str, Any] | None]


_TEMPORAL_TAILS = (
    r"\s+(?:by|on|at|before|due)?\s*(?:today|tonight|tomorrow|yesterday|next week|"
    r"day after tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
    r"(?:\s+at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?)?\s*$",
    r"\s+at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s*$",
    r"\s+in\s+\d+\s+(?:day|days|week|weeks)\s*$",
)


def _strip_temporal_tail(text: str) -> str:
    """Remove a trailing "tomorrow at 5" so it does not end up in the title."""
    for trailer in _TEMPORAL_TAILS:
        text = re.sub(trailer, "", text, flags=re.IGNORECASE).strip(" .,")
    return text


def _title_entities(match: re.Match[str]) -> dict[str, Any] | None:
    """Build CREATE_TASK entities from a captured title plus trailing date/time."""
    raw = (match.group("title") or "").strip(" .,")
    if not raw:
        return None

    entities: dict[str, Any] = {}

    due = resolve_relative_date(raw)
    at = resolve_time(raw)

    # Remove the temporal tail from the title so the task is not called
    # "call the bank tomorrow at 5".
    title = _strip_temporal_tail(raw)

    for word, value in _PRIORITIES.items():
        if re.search(rf"\b{re.escape(word)}\b", title, re.IGNORECASE):
            entities["priority"] = value
            title = re.sub(rf"\b{re.escape(word)}\b", "", title, flags=re.IGNORECASE)
            title = re.sub(r"\s+", " ", title).strip(" .,")
            break

    project = re.search(r"\s+(?:in|for|under)\s+(?:project\s+)?(?P<p>[\w][\w \-]{1,60})$", title)
    if project:
        entities["project"] = project.group("p").strip()
        title = title[: project.start()].strip(" .,")

    if not title:
        return None

    entities["title"] = title
    if due:
        entities["date"] = due
    if at:
        entities["time"] = at
    return entities


def _event_entities(match: re.Match[str]) -> dict[str, Any] | None:
    """Build CREATE_EVENT entities from "schedule a call with Ana on Friday at 3".

    A date is required by the action's spec but *not* required here: if the
    sentence carried no date, the pipeline asks "For when?" rather than
    inventing one, which is the behaviour the whole validator is built around.
    """
    raw = (match.group("title") or "").strip(" .,")
    if not raw:
        return None

    entities: dict[str, Any] = {}
    when = resolve_relative_date(raw)
    at = resolve_time(raw)

    title = _strip_temporal_tail(raw)
    if not title:
        return None

    entities["title"] = title
    if when:
        entities["date"] = when
    if at:
        entities["time"] = at
    return entities


def _note_entities(match: re.Match[str]) -> dict[str, Any] | None:
    """Build CREATE_NOTE entities from "note that the rack has two spare U".

    Only a body is captured. The title is the service's business — it takes the
    first line — so a note dictated aloud is titled exactly like one typed into
    the form.
    """
    body = (match.group("body") or "").strip(" .,")
    return {"body": body} if body else None


def _navigate(match: re.Match[str]) -> dict[str, Any] | None:
    target = (match.group("target") or "").strip(" .,")
    page = NAVIGATION_TARGETS.get(target.lower())
    return {"target": page} if page else None


def _simple(group: str, key: str) -> Callable[[re.Match[str]], dict[str, Any] | None]:
    def extract(match: re.Match[str]) -> dict[str, Any] | None:
        value = (match.group(group) or "").strip(" .,")
        return {key: value} if value else None

    return extract


RULES: tuple[Rule, ...] = (
    # --- activation ----------------------------------------------------------
    Rule(
        Action.ASSISTANT_ACTIVATED,
        re.compile(
            r"^(?:hey |hi |hello |ok |okay )?(?:titan|stc|assistant)"
            r"(?:[,\s]+(?:are you (?:there|ready)|wake up))?[.!?]?$",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),
    # Confirmation and refusal are matched as *exact whole utterances* only.
    # A loose match would let "yes, and also delete the other one" approve
    # something the user was still talking about.
    Rule(
        Action.CONFIRM,
        re.compile(
            r"^(?:yes|yeah|yep|yup|confirm|confirmed|do it|go ahead|proceed|"
            r"affirmative|that's right|correct)$",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),
    Rule(
        Action.CANCEL,
        re.compile(
            r"^(?:cancel|no|nope|never ?mind|forget it|stop|abort|don't|leave it)$",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),

    # --- navigation (checked early: "open settings" is in-app, not Windows) ---
    Rule(
        Action.NAVIGATE,
        re.compile(
            r"^(?:go to|open|show|show me|navigate to|take me to|switch to)\s+"
            r"(?:the\s+)?(?P<target>[\w ]+?)(?:\s+(?:page|screen|tab|view))?$",
            re.IGNORECASE,
        ),
        _navigate,
    ),

    # --- calendar ------------------------------------------------------------
    # Before CREATE_TASK: "schedule a meeting" is an entry in the calendar, not
    # a task called "a meeting".
    Rule(
        Action.CREATE_EVENT,
        re.compile(
            r"^(?:schedule|book|set up|arrange|add|create|new)\s+(?:a\s+|an\s+)?(?:new\s+)?"
            r"(?:event|meeting|appointment|call|catch[- ]?up)\s+"
            r"(?:called\s+|named\s+|titled\s+|for\s+|with\s+|about\s+)?(?P<title>.+)$",
            re.IGNORECASE,
        ),
        _event_entities,
    ),

    # --- notes ---------------------------------------------------------------
    # Also before CREATE_TASK, so "note that the rack is full" is a note rather
    # than a task titled "that the rack is full".
    Rule(
        Action.CREATE_NOTE,
        re.compile(
            r"^(?:note that|note down|make a note(?:\s+(?:that|of|about))?|"
            r"take a note(?:\s+(?:that|of|about))?|new note|write down|jot down|"
            r"remember that)\s+(?P<body>.+)$",
            re.IGNORECASE,
        ),
        _note_entities,
    ),

    # --- tasks ---------------------------------------------------------------
    Rule(
        Action.CREATE_TASK,
        re.compile(
            r"^(?:create|add|new|make)\s+(?:a\s+)?(?:new\s+)?"
            r"(?:task|todo|reminder)\s+(?:to\s+|called\s+|named\s+|for\s+)?"
            r"(?P<title>.+)$",
            re.IGNORECASE,
        ),
        _title_entities,
    ),
    # "add a task" with nothing after it. Matched deliberately and left with no
    # entities, so the validator reports the missing title and the pipeline
    # asks "What should I call it?" — which is what the user meant. Without
    # this the phrase falls through every rule to UNKNOWN and comes back as
    # "I didn't catch a command in that", which is untrue and unhelpful.
    Rule(
        Action.CREATE_TASK,
        re.compile(
            r"^(?:create|add|new|make)\s+(?:a\s+)?(?:new\s+)?(?:task|todo|reminder)$",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),
    Rule(
        Action.COMPLETE_TASK,
        re.compile(
            r"^(?:complete|finish|mark|check off|tick off)\s+"
            r"(?:the\s+)?(?:task\s+)?(?P<task>.+?)"
            r"(?:\s+as\s+(?:done|complete[d]?|finished))?$",
            re.IGNORECASE,
        ),
        _simple("task", "task"),
    ),
    Rule(
        Action.DELETE_TASK,
        re.compile(
            r"^(?:delete|remove|discard)\s+(?:the\s+)?task\s+(?P<task>.+)$",
            re.IGNORECASE,
        ),
        _simple("task", "task"),
    ),
    Rule(
        Action.LIST_TASKS,
        re.compile(
            r"^(?:list|show|show me|what are|what's)\s+(?:my\s+|all\s+|the\s+)?"
            r"(?:tasks|todos)(?:\s+(?:for|due|on)\s+(?P<when>.+))?$",
            re.IGNORECASE,
        ),
        lambda m: (
            {"date": resolve_relative_date(m.group("when"))}
            if m.group("when") and resolve_relative_date(m.group("when"))
            else {}
        ),
    ),

    # --- projects ------------------------------------------------------------
    Rule(
        Action.CREATE_PROJECT,
        re.compile(
            r"^(?:create|add|new|start)\s+(?:a\s+)?(?:new\s+)?project\s+"
            r"(?:called\s+|named\s+)?(?P<name>.+)$",
            re.IGNORECASE,
        ),
        _simple("name", "name"),
    ),
    # As above: "create a project" alone asks for the name rather than
    # pretending not to have understood.
    Rule(
        Action.CREATE_PROJECT,
        re.compile(
            r"^(?:create|add|new|start)\s+(?:a\s+)?(?:new\s+)?project$",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),
    Rule(
        Action.LIST_PROJECTS,
        re.compile(
            r"^(?:list|show|show me|what are)\s+(?:my\s+|all\s+|the\s+)?projects$",
            re.IGNORECASE,
        ),
        lambda m: {},
    ),

    # --- Windows -------------------------------------------------------------
    Rule(
        Action.WEB_SEARCH,
        re.compile(
            r"^(?:search|google|look up|find)\s+(?:the\s+web\s+for\s+|for\s+|online\s+for\s+)?"
            r"(?P<query>.+?)(?:\s+(?:on|in)\s+(?:the\s+)?(?:web|internet|google))?$",
            re.IGNORECASE,
        ),
        _simple("query", "query"),
    ),
    Rule(
        Action.OPEN_URL,
        re.compile(
            r"^(?:open|go to|browse to|visit)\s+(?P<target>(?:https?://|www\.)\S+"
            r"|\S+\.(?:com|net|org|io|dev|co|pk|gov|edu)(?:/\S*)?)$",
            re.IGNORECASE,
        ),
        _simple("target", "target"),
    ),
    Rule(
        Action.OPEN_FOLDER,
        re.compile(
            r"^(?:open|show)\s+(?:the\s+)?(?P<target>.+?)\s+folder$",
            re.IGNORECASE,
        ),
        _simple("target", "target"),
    ),
    Rule(
        Action.CLOSE_APPLICATION,
        re.compile(
            r"^(?:close|quit|exit|kill|shut down)\s+(?P<target>[\w .+-]+?)"
            r"(?:\s+(?:app|application|program|window))?$",
            re.IGNORECASE,
        ),
        _simple("target", "target"),
    ),
    Rule(
        Action.OPEN_APPLICATION,
        re.compile(
            r"^(?:open|launch|start|run)\s+(?P<target>[\w .+-]+?)"
            r"(?:\s+(?:app|application|program))?$",
            re.IGNORECASE,
        ),
        _simple("target", "target"),
    ),

    # --- in-app search -------------------------------------------------------
    Rule(
        Action.SEARCH,
        re.compile(
            r"^(?:find|search for)\s+(?P<query>.+?)\s+(?:in|inside)\s+"
            r"(?:titan|titan controls|stc|the app)$",
            re.IGNORECASE,
        ),
        _simple("query", "query"),
    ),
)


class DeterministicResolver:
    """Ordered rule matching over normalized input.

    Rule order matters and is part of the design: NAVIGATE is tried before
    OPEN_APPLICATION so "open settings" opens the Settings page rather than
    hunting for a program called "settings".
    """

    def __init__(self, rules: tuple[Rule, ...] = RULES) -> None:
        self._rules = rules

    def resolve(self, normalized: str, *, raw_input: str = "") -> Intent | None:
        """Return an Intent when a rule matches confidently, else ``None``."""
        if not normalized:
            return None

        text = strip_leading_politeness(normalized)
        if not text:
            # Input was nothing but a wake word.
            return Intent(
                action=Action.ASSISTANT_ACTIVATED,
                source=CommandSource.DETERMINISTIC,
                raw_input=raw_input,
                normalized=normalized,
            )

        for rule in self._rules:
            match = rule.pattern.match(text)
            if not match:
                continue
            entities = rule.extract(match)
            if entities is None:
                # Structural match, unusable capture: let the model try.
                continue
            return Intent(
                action=rule.action,
                entities=self._restore_casing(entities, raw_input),
                confidence=1.0,
                source=CommandSource.DETERMINISTIC,
                raw_input=raw_input,
                normalized=normalized,
            )

        return None

    # Entities the user authored, where their capitalisation is theirs to keep.
    # Enum-like values (priority, status) and machine formats (date, time) are
    # deliberately absent — those are normalised, not quoted back.
    _CASED_ENTITIES = ("title", "name", "query", "task", "project", "body", "notes")

    @classmethod
    def _restore_casing(cls, entities: dict[str, Any], raw_input: str) -> dict[str, Any]:
        """Give user-authored text back its original capitalisation.

        Matching runs on lowercased text, so without this a project named
        "Infrastructure Migration" would be stored as "infrastructure
        migration".
        """
        if not raw_input:
            return entities
        return {
            key: recover_case(value, raw_input)
            if key in cls._CASED_ENTITIES and isinstance(value, str)
            else value
            for key, value in entities.items()
        }
