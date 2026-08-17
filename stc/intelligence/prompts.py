"""Prompt construction for intent extraction.

The prompt is engineered for one job and constrained hard:

* the action list is injected from the *actual* vocabulary, so the prompt can
  never drift from what the validator will accept;
* the model is told to emit a single JSON object and nothing else;
* today's date is supplied, because "tomorrow" is meaningless without it;
* few-shot examples cover the shapes that matter, including the two cases
  models get wrong most often — missing information, and requests that are not
  commands at all.

Even a perfectly-followed prompt is not a security control. Everything here is
a *quality* measure; the validator is the control.
"""

from __future__ import annotations

from datetime import date

from stc.commands.vocabulary import MODEL_ALLOWED, SPECS

THINKING_SUPPRESSION = "/no_think"
"""Appended for hybrid Qwen3 models, which otherwise emit a reasoning block.
Ignored by the *-Instruct-2507 line, which has no thinking mode."""

MAX_INPUT_CHARS = 400
"""Commands are sentences. Anything longer is truncated rather than allowed to
consume the context window."""


def _action_catalogue() -> str:
    """Render the model-permitted actions and their entities."""
    lines = []
    for action in sorted(MODEL_ALLOWED, key=lambda a: a.value):
        spec = SPECS[action]
        required = ", ".join(spec.required) or "none"
        optional = ", ".join(spec.optional) or "none"
        lines.append(
            f"- {action.value}: {spec.description} "
            f"(required: {required}; optional: {optional})"
        )
    return "\n".join(lines)


SYSTEM_PROMPT_TEMPLATE = """\
You convert a user's sentence into ONE structured command for Smart Titan \
Controls, a desktop productivity assistant.

Reply with a single JSON object and nothing else. No prose, no markdown, no \
code fences.

Schema:
{{"intent": "<ACTION>", "entities": {{...}}, "confidence": <0.0-1.0>}}

Allowed actions (use these names exactly):
{catalogue}

Rules:
1. Choose exactly one action from the list. If none fits, use \
{{"intent": "UNKNOWN", "entities": {{}}, "confidence": 0.0}}.
2. Only include entities listed for the chosen action. Never invent entity names.
3. Never guess a missing value. Omit the entity instead and lower confidence.
4. Dates are "YYYY-MM-DD". Times are 24-hour "HH:MM". Today is {today} ({weekday}).
5. "priority" is one of: low, normal, high, urgent.
6. Keep titles as the user phrased them, without the date or time words.
7. Set confidence below 0.5 when the sentence is ambiguous.
8. You describe the command only. You never execute anything.
"""


def build_system_prompt(today: date | None = None) -> str:
    """Assemble the system prompt for the current vocabulary and date."""
    reference = today or date.today()
    return SYSTEM_PROMPT_TEMPLATE.format(
        catalogue=_action_catalogue(),
        today=reference.isoformat(),
        weekday=reference.strftime("%A"),
    )


# Few-shot examples. Kept short — each costs context on every single call.
FEW_SHOT: tuple[tuple[str, str], ...] = (
    (
        "remind me to send the invoice to acme on friday at 4pm",
        '{"intent":"CREATE_TASK","entities":{"title":"Send the invoice to Acme",'
        '"date":"{friday}","time":"16:00"},"confidence":0.94}',
    ),
    (
        "push the presentation task to next week",
        '{"intent":"SCHEDULE_TASK","entities":{"task":"presentation",'
        '"date":"{next_week}"},"confidence":0.81}',
    ),
    (
        "what have I got on today",
        '{"intent":"LIST_TASKS","entities":{"date":"{today}"},"confidence":0.9}',
    ),
    (
        "put together something about the thing",
        '{"intent":"UNKNOWN","entities":{},"confidence":0.1}',
    ),
)


def build_user_prompt(text: str, *, suppress_thinking: bool = False) -> str:
    """Wrap the user's sentence for the model."""
    trimmed = text.strip()[:MAX_INPUT_CHARS]
    prompt = f"Sentence: {trimmed}\nJSON:"
    if suppress_thinking:
        prompt = f"{THINKING_SUPPRESSION}\n{prompt}"
    return prompt


def build_examples_block(today: date | None = None) -> str:
    """Render few-shot examples with the placeholder dates resolved."""
    from datetime import timedelta

    reference = today or date.today()
    friday = reference + timedelta(days=(4 - reference.weekday()) % 7 or 7)
    next_week = reference + timedelta(days=7)

    rendered = []
    for sentence, answer in FEW_SHOT:
        resolved = (
            answer.replace("{friday}", friday.isoformat())
            .replace("{next_week}", next_week.isoformat())
            .replace("{today}", reference.isoformat())
        )
        rendered.append(f"Sentence: {sentence}\nJSON: {resolved}")
    return "\n\n".join(rendered)
