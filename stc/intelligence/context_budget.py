"""The context ceiling, and the arithmetic that enforces it.

STC pins the model's context window to **1024 tokens**. That is a product
decision, not a tuning parameter: the KV cache is the one allocation that
scales without limit, and an assistant that parses one sentence into one small
JSON object has no honest use for more.

A constant on its own would be a comment. What makes the ceiling real is that
every stage measures against it:

* :func:`clamp_context` is the only way a context size reaches the runtime, so
  a config file, an environment variable or a resource-policy decision cannot
  raise it — only lower it;
* :func:`plan` divides that window into an output reservation and an input
  allowance, and :func:`fit` renders the system prompt at the richest detail
  level that fits the allowance, dropping few-shot examples and then entity
  detail rather than overflowing;
* the count comes from the **model's own tokenizer** when one is loaded, and
  from a deliberately pessimistic character heuristic when one is not.

The failure this prevents is specific and was real: the previous prompt was
~1080 tokens, so at a 1024-token window llama.cpp would silently discard the
front of the system prompt — the rules and half the action catalogue — and the
model would answer from a truncated brief with no error anywhere.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from stc.core.limits import (
    MAX_CHAT_CONTEXT_TOKENS,
    MAX_CONTEXT_TOKENS,
    MIN_CONTEXT_TOKENS,
    clamp_chat_context,
    clamp_context,
)
from stc.core.logging_setup import get_logger

_log = get_logger("intelligence.budget")

# Re-exported so callers that reason about prompts have one import rather than
# two. The definitions live in `stc.core.limits` because the resource policy
# needs the same ceiling and must not import this layer — see that module.
__all__ = [
    "MAX_CHAT_CONTEXT_TOKENS",
    "MAX_CONTEXT_TOKENS",
    "MIN_CONTEXT_TOKENS",
    "MIN_OUTPUT_TOKENS",
    "SAFETY_MARGIN_TOKENS",
    "Budget",
    "TokenCounter",
    "clamp_chat_context",
    "clamp_context",
    "count_tokens",
    "estimate_tokens",
    "fit",
    "plan",
    "plan_chat",
]

SAFETY_MARGIN_TOKENS = 40
"""Chat-template wrapper tokens (`<|im_start|>system`, role markers, the
trailing assistant turn) that the prompt text itself does not contain.
Measured at 28 for ChatML with two messages; rounded up."""

MIN_OUTPUT_TOKENS = 96
"""An intent object is ~40 tokens. Below this a legitimate answer with a long
title would be cut off mid-string and parse as nothing."""

OUTPUT_CONTEXT_RATIO = 4
"""At most a quarter of the window is reserved for the answer. Reserving more
starves the catalogue the answer has to choose from."""

CHARS_PER_TOKEN = 3.4
"""Pessimistic. English averages ~4 chars/token, but this prompt is dense with
SCREAMING_SNAKE identifiers and punctuation, which tokenize far worse. Being
wrong in the optimistic direction means silent truncation, so the heuristic
leans the other way."""

TokenCounter = Callable[[str], int]
"""Counts tokens in a string. Supplied by the runtime when a model is loaded."""


def estimate_tokens(text: str) -> int:
    """Token count without a tokenizer. Deliberately over-estimates."""
    if not text:
        return 0
    return int(len(text) / CHARS_PER_TOKEN) + 1


def count_tokens(text: str, counter: TokenCounter | None = None) -> int:
    """Token count, exact when a tokenizer is available.

    A tokenizer that raises is treated as absent rather than fatal: a wrong
    count degrades the prompt, a raised exception loses the command.
    """
    if counter is not None:
        try:
            return counter(text)
        except Exception:
            _log.debug("Tokenizer failed; falling back to estimate", exc_info=True)
    return estimate_tokens(text)


@dataclass(frozen=True, slots=True)
class Budget:
    """How one context window is divided."""

    context_tokens: int
    output_tokens: int
    input_allowance: int
    """Tokens available for the system prompt and the user's sentence
    together, after the output reservation and the template margin."""

    def fits(self, tokens: int) -> bool:
        return tokens <= self.input_allowance


def _divide(context: int, max_output_tokens: int, ratio: int) -> Budget:
    output = max(
        MIN_OUTPUT_TOKENS,
        min(int(max_output_tokens), context // ratio),
    )
    allowance = context - output - SAFETY_MARGIN_TOKENS
    return Budget(context, output, max(0, allowance))


def plan(context_tokens: int, max_output_tokens: int) -> Budget:
    """Divide an *intent-parsing* window into output and input allowances."""
    return _divide(clamp_context(context_tokens), max_output_tokens, OUTPUT_CONTEXT_RATIO)


CHAT_OUTPUT_CONTEXT_RATIO = 3
"""A conversational window gives a third to the answer, where intent parsing
gives a quarter.

The two ratios differ because the two answers differ. An intent object is
forty tokens and reserving more than a quarter of the window for it starves
the catalogue it has to choose from; a conversational reply is a paragraph,
and a reply cut off mid-sentence is worse than a slightly shorter history."""


def plan_chat(context_tokens: int, max_output_tokens: int) -> Budget:
    """Divide a *conversational* window.

    A separate function rather than a parameter on `plan`, because the two
    clamps are separate product ceilings and routing both through one call
    would make it possible to hand chat's 2048 to the intent path by passing
    the wrong argument. There is no argument to pass wrongly here.
    """
    return _divide(
        clamp_chat_context(context_tokens), max_output_tokens, CHAT_OUTPUT_CONTEXT_RATIO
    )


def fit(
    variants: Sequence[str],
    budget: Budget,
    *,
    reserved: int = 0,
    counter: TokenCounter | None = None,
) -> tuple[str, int]:
    """Pick the richest prompt variant that fits, in the order given.

    `variants` runs from most detailed to least. `reserved` is what the user's
    own sentence will cost, which is part of the same allowance.

    Returns the chosen text and its token count. If even the leanest variant
    is too large the text is truncated on a line boundary — a truncated brief
    the caller knows about is recoverable, and silent overflow is not.
    """
    allowance = budget.input_allowance - max(0, reserved)

    for index, text in enumerate(variants):
        tokens = count_tokens(text, counter)
        if tokens <= allowance:
            if index:
                _log.debug(
                    "Prompt reduced to detail level %d (%d/%d tokens)",
                    index, tokens, allowance,
                )
            return text, tokens

    leanest = variants[-1] if variants else ""
    trimmed = _truncate_to(leanest, allowance, counter)
    _log.warning(
        "Even the leanest prompt exceeds the %d-token allowance; truncated to %d",
        allowance, count_tokens(trimmed, counter),
    )
    return trimmed, count_tokens(trimmed, counter)


def _truncate_to(text: str, allowance: int, counter: TokenCounter | None) -> str:
    """Drop whole lines from the end until the text fits."""
    if allowance <= 0:
        return ""
    lines = text.splitlines()
    while lines and count_tokens("\n".join(lines), counter) > allowance:
        lines.pop()
    return "\n".join(lines)
