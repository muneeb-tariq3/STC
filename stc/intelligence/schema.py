"""Structured output — the contract between the model and the validator.

The model is asked for exactly this:

    {
        "intent": "CREATE_TASK",
        "entities": {
            "title": "Finish STC presentation",
            "date": "2026-08-10",
            "time": "17:00",
            "priority": "normal"
        },
        "confidence": 0.93
    }

Real models sometimes wrap that in a code fence, prefix it with a sentence, or
emit two objects. This module extracts the first well-formed object and hands
it on; anything it cannot parse becomes `UNKNOWN`, which the validator rejects.

Repair here is strictly *syntactic*. Nothing in this module decides that a
missing field should be filled in — that would be inventing user intent.
"""

from __future__ import annotations

import json
import re
from typing import Any

from stc.core.logging_setup import get_logger

_log = get_logger("intelligence.schema")

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE | re.MULTILINE)
_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)

REQUIRED_KEYS = ("intent", "entities", "confidence")


def extract_json_object(raw: str) -> dict[str, Any] | None:
    """Pull the first complete JSON object out of model output.

    Returns ``None`` when nothing parseable is present.
    """
    if not raw:
        return None

    text = _THINK_BLOCK.sub("", raw)
    text = _FENCE.sub("", text).strip()

    # Fast path: the whole response is the object.
    try:
        payload = json.loads(text)
        if isinstance(payload, dict):
            return payload
    except json.JSONDecodeError:
        pass

    # Otherwise scan for a balanced {...}, tracking string state so a brace
    # inside a title doesn't end the object early.
    start = text.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start : index + 1]
                    try:
                        payload = json.loads(candidate)
                    except json.JSONDecodeError:
                        break
                    if isinstance(payload, dict):
                        return payload
                    break
        start = text.find("{", start + 1)

    _log.debug("No JSON object found in model output: %r", raw[:200])
    return None


def normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Coerce a parsed object into the canonical shape.

    Tolerates the near-misses models actually produce — ``action`` instead of
    ``intent``, ``args`` instead of ``entities``, a missing confidence — while
    leaving the *meaning* untouched.
    """
    intent = payload.get("intent") or payload.get("action") or payload.get("command") or ""

    entities = payload.get("entities")
    if not isinstance(entities, dict):
        entities = payload.get("args") if isinstance(payload.get("args"), dict) else {}
    if not isinstance(entities, dict):
        entities = {}

    try:
        confidence = float(payload.get("confidence", 0.5))
    except (TypeError, ValueError):
        confidence = 0.5

    return {
        "intent": str(intent).strip().upper(),
        "entities": {str(k): v for k, v in entities.items()},
        "confidence": max(0.0, min(1.0, confidence)),
    }


def parse_model_output(raw: str) -> dict[str, Any]:
    """Model text to canonical payload. Never raises.

    An unparseable response yields an `UNKNOWN` payload at zero confidence,
    which the validator refuses — a bad generation degrades to "I didn't
    understand", never to an executed action.
    """
    payload = extract_json_object(raw)
    if payload is None:
        return {"intent": "UNKNOWN", "entities": {}, "confidence": 0.0}
    return normalize_payload(payload)


# The JSON Schema for the contract. Documentation and test fixture; also usable
# as a GBNF-style grammar source should constrained decoding be tightened later.
INTENT_JSON_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "STC structured intent",
    "type": "object",
    "required": ["intent", "entities", "confidence"],
    "additionalProperties": False,
    "properties": {
        "intent": {
            "type": "string",
            "description": "An action name from the closed vocabulary.",
        },
        "entities": {
            "type": "object",
            "description": "Only entity names declared by the chosen action.",
            "additionalProperties": {"type": ["string", "number", "boolean", "null"]},
        },
        "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
    },
}
