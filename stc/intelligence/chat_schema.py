"""Structured output for the conversational model.

The Chatbot can now carry out actions, so its model output reaches a validator
and, past that, a service. That raises the bar on what "the model replied" is
allowed to mean: free-form text must never become an execution, and this module
is the boundary that enforces it.

Two shapes, and exactly two:

    {"type": "action", "intent": "CREATE_TASK",
     "entities": {"title": "...", "date": "2026-08-21"}, "confidence": 0.93}

    {"type": "conversation", "response": "..."}

Anything else — malformed JSON, an unknown action, a shape that is neither —
degrades to conversation carrying the raw text, or to nothing. It never
degrades to an execution. That is the single rule this file exists to keep.

The model is only asked for the *action* shape when the NLP pipeline has
already decided the message is an instruction it could not fully resolve, and
even then it is told what has already been extracted so it neither re-guesses
a date nor contradicts one. Conversation is plain prose with no JSON at all,
because asking a 1.5B model to wrap a paragraph in JSON is a reliability cost
paid on every single turn for no benefit.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from stc.commands.vocabulary import MODEL_ALLOWED, SPECS, Action, parse_action
from stc.core.logging_setup import get_logger
from stc.intelligence.chat_prompts import strip_reasoning
from stc.intelligence.schema import extract_json_object

_log = get_logger("intelligence.chat_schema")

ACTION = "action"
CONVERSATION = "conversation"


@dataclass(slots=True)
class ChatOutput:
    """What the model said, after parsing and before anything acts on it."""

    kind: str = CONVERSATION
    response: str = ""
    intent: Action = Action.UNKNOWN
    entities: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    malformed: bool = False
    """True when an action shape was attempted and could not be understood.
    Distinct from a conversational reply, because the caller should say "I
    didn't follow that" rather than showing the user a broken object."""

    @property
    def is_action(self) -> bool:
        return self.kind == ACTION and self.intent is not Action.UNKNOWN

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.kind,
            "response": self.response,
            "intent": self.intent.value,
            "entities": self.entities,
            "confidence": round(self.confidence, 3),
        }


def build_action_schema(*, limit: int = 0) -> str:
    """The compact action catalogue the model chooses from.

    Rendered from `SPECS`, so it cannot drift from what the validator accepts,
    and restricted to `MODEL_ALLOWED`, so actions a model may never originate
    are not even visible to it. `limit` trims the list when the window is
    tight; callers pass the actions the pipeline already thinks are plausible.
    """
    lines = []
    for action in sorted(MODEL_ALLOWED, key=lambda item: item.value):
        spec = SPECS[action]
        required = ",".join(spec.required)
        optional = ",".join(spec.optional)
        parts = [action.value]
        if required:
            parts.append(f"!{required}")
        if optional:
            parts.append(f"?{optional}")
        lines.append(" ".join(parts))
        if limit and len(lines) >= limit:
            break
    return "\n".join(lines)


def build_action_prompt(
    message: str,
    *,
    known: dict[str, Any] | None = None,
    candidates: list[str] | None = None,
    today: str = "",
) -> str:
    """Ask for one action object, given what is already known.

    `known` is what the local pipeline extracted. Passing it does two things
    that matter: it shortens the answer the model has to produce, and it stops
    the model volunteering a different date for a phrase that was already
    resolved exactly.
    """
    catalogue = (
        "\n".join(candidates) if candidates else build_action_schema()
    )
    known_block = ""
    if known:
        pairs = ", ".join(f'"{key}": {json.dumps(value)}' for key, value in known.items())
        known_block = (
            f"\nAlready worked out (do not change these, do not repeat them "
            f"unless asked): {{{pairs}}}"
        )
    date_block = f"\nToday is {today}." if today else ""

    return (
        "Pick ONE command for the user's request and reply with a single JSON "
        "object, nothing else.\n"
        'Format: {"type":"action","intent":"ACTION_NAME","entities":{},'
        '"confidence":0.0-1.0}\n'
        "If the request is not one of these commands, reply exactly "
        '{"type":"conversation"}.\n'
        f"Commands (! = required, ? = optional):\n{catalogue}"
        f"{date_block}{known_block}\n\n"
        f"Request: {message}\n"
        "JSON:"
    )


def parse_action_output(raw: str) -> ChatOutput:
    """Parse a reply that was asked for in the action shape.

    Lenient about wrapping and strict about meaning. Prose around the object
    is tolerated because small models add it; an unrecognised action is not,
    because the whole point of a closed vocabulary is that it is closed.
    """
    text = strip_reasoning(raw or "")
    if not text:
        return ChatOutput(kind=CONVERSATION, response="", malformed=True)

    payload = extract_json_object(text)
    if payload is None:
        # No object at all. If the model wrote prose, that is a conversational
        # answer and worth showing; it is not an action, which is what matters.
        return ChatOutput(kind=CONVERSATION, response=text, malformed=True)

    kind = str(payload.get("type", "")).strip().lower()
    if kind == CONVERSATION:
        return ChatOutput(
            kind=CONVERSATION,
            response=str(payload.get("response", "")).strip(),
        )

    if kind and kind != ACTION:
        _log.info("Unrecognised output type %r; treating as conversation", kind)
        return ChatOutput(kind=CONVERSATION, response=text, malformed=True)

    action = parse_action(str(payload.get("intent", "")))
    if action is Action.UNKNOWN:
        return ChatOutput(kind=CONVERSATION, response="", malformed=True)

    if action not in MODEL_ALLOWED:
        # The catalogue never offered it. A model naming it anyway is exactly
        # the case the allow-list exists for.
        _log.warning("Model proposed %s, which it may not originate", action.value)
        return ChatOutput(kind=CONVERSATION, response="", malformed=True)

    entities = payload.get("entities")
    if not isinstance(entities, dict):
        entities = {}

    try:
        confidence = float(payload.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0

    return ChatOutput(
        kind=ACTION,
        intent=action,
        entities={str(key): value for key, value in entities.items()},
        confidence=max(0.0, min(1.0, confidence)),
    )
