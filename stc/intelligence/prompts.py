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

**Every line here is paid for on every call.** STC's window is 1024 tokens
(`context_budget.MAX_CONTEXT_TOKENS`), and the prose catalogue this module
used to render came to ~1080 tokens on its own — the whole window, before the
user had said anything. llama.cpp does not complain about that: it drops the
front of the prompt and answers from what is left.

So the catalogue is rendered in a **terse notation** instead:

    CREATE_TASK !title ?date,time,priority,project,notes

`!` marks required entities and `?` optional ones. The action names carry the
meaning the descriptions used to, at roughly a fifth of the cost. Several
detail levels are offered to :func:`stc.intelligence.context_budget.fit`,
which picks the richest one that actually fits the window it was given.
"""

from __future__ import annotations

from datetime import date

from stc.commands.vocabulary import MODEL_ALLOWED, SPECS

THINKING_SUPPRESSION = "/no_think"
"""Appended for hybrid Qwen3 models, which otherwise emit a reasoning block.

Qwen3-1.7B is a hybrid model, so this is load-bearing rather than decorative:
without it the model spends most of a 1024-token window thinking out loud
before it writes any JSON, and an intent-parsing call has nothing to reason
about. Ignored by the *-Instruct-2507 line, which has no thinking mode."""

MAX_INPUT_CHARS = 400
"""Commands are sentences. Anything longer is truncated rather than allowed to
consume the context window."""


def _action_catalogue(*, with_optional: bool = True) -> str:
    """Render the model-permitted actions in the terse notation.

    Sorted, so the prompt is byte-identical between runs: a diff in a log then
    means the vocabulary changed, not that a set iterated differently.
    """
    lines = []
    for action in sorted(MODEL_ALLOWED, key=lambda a: a.value):
        spec = SPECS[action]
        parts = [action.value]
        if spec.required:
            parts.append("!" + ",".join(spec.required))
        if with_optional and spec.optional:
            parts.append("?" + ",".join(spec.optional))
        lines.append(" ".join(parts))
    return "\n".join(lines)


SYSTEM_PROMPT_TEMPLATE = """Convert the user's sentence into ONE command for \
Titan Controls, a desktop assistant. Reply with a single JSON object, nothing else.

{{"intent":"ACTION","entities":{{}},"confidence":0.0-1.0}}

Actions (! required, ? optional):
{catalogue}

Rules:
1. Pick one action. None fits -> {{"intent":"UNKNOWN","entities":{{}},"confidence":0.0}}.
2. Use only that action's listed entities. Never invent an entity name.
3. Never guess a missing value: omit it and lower confidence.
4. Dates "YYYY-MM-DD", times 24h "HH:MM". Today is {today} ({weekday}).
5. priority: low|normal|high|urgent.
6. Titles keep the user's wording, without the date or time words.
7. Confidence below 0.5 when ambiguous.
8. You describe the command. You never execute anything.
"""

LEAN_PROMPT_TEMPLATE = """Convert the sentence into ONE Titan Controls command. \
Reply with one JSON object only: {{"intent":"ACTION","entities":{{}},"confidence":0.0-1.0}}

Actions (! required):
{catalogue}

Use only the listed entities. Never guess a missing value — omit it. \
Dates "YYYY-MM-DD", times "HH:MM". Today is {today} ({weekday}). \
No match -> intent UNKNOWN, confidence 0.0.
"""


def build_system_prompt(today: date | None = None, *, lean: bool = False) -> str:
    """Assemble the system prompt for the current vocabulary and date.

    `lean` drops every optional-entity list and most of the rule block. It is
    what the budget falls back to when the resource policy has handed the
    model a smaller window than usual — a briefer catalogue the model can see
    all of beats a full one it can only see the end of.
    """
    reference = today or date.today()
    template = LEAN_PROMPT_TEMPLATE if lean else SYSTEM_PROMPT_TEMPLATE
    return template.format(
        catalogue=_action_catalogue(with_optional=not lean),
        today=reference.isoformat(),
        weekday=reference.strftime("%A"),
    )


# Few-shot examples. Kept short — each costs context on every single call, and
# the budget drops them one at a time before it touches the catalogue.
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


def build_examples_block(today: date | None = None, *, limit: int = 0) -> str:
    """Render few-shot examples with the placeholder dates resolved.

    `limit` caps how many are rendered, so the budget can trade examples for
    room rather than choosing between all of them and none.
    """
    from datetime import timedelta

    reference = today or date.today()
    friday = reference + timedelta(days=(4 - reference.weekday()) % 7 or 7)
    next_week = reference + timedelta(days=7)

    selected = FEW_SHOT if limit <= 0 else FEW_SHOT[:limit]
    rendered = []
    for sentence, answer in selected:
        resolved = (
            answer.replace("{friday}", friday.isoformat())
            .replace("{next_week}", next_week.isoformat())
            .replace("{today}", reference.isoformat())
        )
        rendered.append(f"Sentence: {sentence}\nJSON: {resolved}")
    return "\n\n".join(rendered)


def build_prompt_variants(today: date | None = None) -> tuple[str, ...]:
    """System-prompt candidates, richest first, for the context budget.

    The order encodes what is worth losing first. Examples go before catalogue
    detail, because a model that has seen the whole action list can still pick
    the right action from a bare name — while one that never saw an action at
    all cannot emit it, and the sentence degrades to UNKNOWN.
    """
    full = build_system_prompt(today)
    lean = build_system_prompt(today, lean=True)
    return (
        f"{full}\nExamples:\n{build_examples_block(today)}",
        f"{full}\nExamples:\n{build_examples_block(today, limit=2)}",
        full,
        f"{lean}\nExamples:\n{build_examples_block(today, limit=1)}",
        lean,
    )
