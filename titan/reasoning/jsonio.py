"""Reading JSON out of small-model output, and nothing more.

A quantised local model asked for JSON will still sometimes wrap it in a code
fence, prefix it with a sentence, or leave an unclosed ``<think>`` block in
front of it. This module extracts the first well-formed object and strips the
reasoning; it never *repairs meaning* — a missing field stays missing, because
inventing one is inventing intent.

Kept self-contained (no `stc` import) so the reasoning package stays pure and
independently testable.
"""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE = re.compile(r"```(?:json)?|```", re.IGNORECASE)
_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_ORPHAN_THINK = re.compile(r"<think>.*", re.IGNORECASE | re.DOTALL)


def strip_reasoning(text: str) -> str:
    """Remove a model's private deliberation, however it is delimited."""
    if not text:
        return ""
    cleaned = _THINK_BLOCK.sub("", text)
    if "<think>" in cleaned and "</think>" not in cleaned:
        cleaned = _ORPHAN_THINK.sub("", cleaned)
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>")[-1]
    return cleaned.strip()


def extract_json_object(raw: str) -> dict[str, Any] | None:
    """The first complete JSON object in ``raw``, or ``None``.

    Scans for a balanced ``{...}`` while tracking string state, so a brace
    inside a quoted value does not end the object early.
    """
    if not raw:
        return None
    text = _FENCE.sub("", strip_reasoning(raw)).strip()

    try:
        payload = json.loads(text)
        if isinstance(payload, dict):
            return payload
    except json.JSONDecodeError:
        pass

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
                    return payload if isinstance(payload, dict) else None
        start = text.find("{", start + 1)
    return None


def as_str_list(value: Any, *, limit: int = 12) -> list[str]:
    """Coerce a model field that should be a list of short strings."""
    if isinstance(value, str):
        value = [value] if value.strip() else []
    if not isinstance(value, (list, tuple)):
        return []
    out: list[str] = []
    for item in value:
        text = str(item).strip()
        if text:
            out.append(text[:280])
        if len(out) >= limit:
            break
    return out


def as_dict(value: Any) -> dict[str, Any]:
    return {str(k): v for k, v in value.items()} if isinstance(value, dict) else {}


def as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"true", "yes", "1", "y"}
