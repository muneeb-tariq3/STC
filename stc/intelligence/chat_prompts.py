"""Prompt construction for conversation.

The chatbot's prompt has the opposite shape to the intent parser's. That one
renders a machine-readable catalogue and demands JSON; this one describes the
product in prose and asks for a short, plain answer. What they share is the
discipline: every line is paid for on every call, and the window is 2048
tokens, so the brief is written to be complete rather than long.

Three things this prompt is responsible for, in the order they matter:

* **Telling the model it cannot act.** The chatbot has no path to any service
  -- there is nothing wired to it, which is the real control -- but a model
  that believes it just created a task will *say* it created a task, and the
  user will believe it. So the brief is explicit, and `ChatService` detects
  action-shaped requests independently rather than trusting this.
* **Suppressing the reasoning block.** This is the single most important
  thing in this file, and asking politely does not achieve it. The model's own
  chat template -- read out of the GGUF, not guessed -- ends every prompt with:

      <|Assistant|><think>\n

  so the model is *already inside* a reasoning block before it writes a token.
  A measured 160-token reply was 160 tokens of deliberation with the answer
  never reached: "Okay, so I'm trying to figure out how to break a big project
  into smaller tasks. I've heard people talk about time blocks..." and then the
  budget ran out.

  `build_raw_prompt` therefore formats the prompt itself and closes the block
  immediately -- `<think>\n</think>\n\n` -- so generation starts at the
  answer. `/no_think` is kept as a hint and `strip_reasoning` as a backstop,
  but the pre-closed block is the mechanism.
* **Keeping the answer short.** Left alone, a distilled reasoning model writes
  six paragraphs about a two-sentence question, and every token is ~0.4 s.
"""

from __future__ import annotations

import re

from stc.core.limits import MAX_CHAT_CONTEXT_TOKENS
from stc.intelligence.context_budget import Budget, TokenCounter, count_tokens

# DeepSeek's own role markers, taken verbatim from `tokenizer.chat_template`
# in the GGUF. They are fullwidth-pipe glyphs, not ASCII bars, and a lookalike
# would tokenize as ordinary punctuation the model has never seen in that
# position -- so they are defined once, here, and never retyped.
USER_MARK = "<｜User｜>"
ASSISTANT_MARK = "<｜Assistant｜>"
END_MARK = "<｜end▁of▁sentence｜>"

CLOSED_THINK = "<think>\n</think>\n\n"
"""An opened-and-closed reasoning block.

The template appends `<think>\n` on its own; this reproduces that and shuts it
again, which is what makes the next token the beginning of an answer rather
than the beginning of a monologue."""

STOP_SEQUENCES = [END_MARK, USER_MARK]

NO_THINK = "/no_think"
"""Asks a hybrid or distilled reasoning model to answer directly.

Honoured by the Qwen line and by the R1 distillations trained from it. When it
is not honoured, `strip_reasoning` removes the block after the fact -- so this
is an optimisation (fewer tokens generated) rather than the correctness
mechanism."""

MAX_MESSAGE_CHARS = 800
"""A chat message is a message. Anything longer is truncated rather than
allowed to spend the whole window on one turn."""

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_ORPHAN_OPEN = re.compile(r"^\s*<think>.*", re.DOTALL | re.IGNORECASE)
_ORPHAN_CLOSE = re.compile(r"^.*?</think>", re.DOTALL | re.IGNORECASE)


SYSTEM_PROMPT = """You are Titan, the assistant inside Titan Controls -- a \
private productivity application that runs entirely on the user's own Windows \
computer. Nothing the user says leaves their machine.

What Titan Controls does: tasks with due dates and priorities, projects that \
group them, a calendar, notes, saved links and files, a log of past activity, \
launching and closing Windows applications, and web searches opened in the \
user's browser. It can be driven by typing, by voice, or by clicking.

Your job is to talk with the user: answer questions, explain how something \
works, suggest better ways to organise their work, and help them think a plan \
through.

You cannot perform any of those actions yourself. You have no tools and no \
access to their data. When the user asks for something to be *done* -- adding a \
task, opening an application, scheduling anything -- say plainly that the \
Assistant page is what carries actions out, and tell them the words to use \
there. Never claim to have done something.

Answer in plain language and stay brief: two or three sentences, or a short \
list when the question genuinely has several parts. Do not invent features \
that are not in the description above; if you do not know, say so."""


def clip(text: str, limit: int = MAX_MESSAGE_CHARS) -> str:
    """Bound one message. Truncation is marked so the model does not read a
    severed sentence as a complete thought."""
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " …"


def build_system_prompt(*, suppress_thinking: bool) -> str:
    return f"{SYSTEM_PROMPT}\n\n{NO_THINK}" if suppress_thinking else SYSTEM_PROMPT


def build_user_prompt(message: str, *, suppress_thinking: bool) -> str:
    text = clip(message)
    return f"{text}\n{NO_THINK}" if suppress_thinking else text


def build_raw_prompt(
    system_prompt: str,
    user_prompt: str,
    history: list[tuple[str, str]] | tuple[tuple[str, str], ...] = (),
    *,
    suppress_thinking: bool = True,
) -> str:
    """Format the whole prompt the way the model's own template would -- and
    then close the reasoning block it would have left open.

    Reproducing a template by hand is normally a mistake, so the reason for it
    is worth stating: the template is not wrong, it is *unhelpful for this
    workload*. It is built for a reasoning model answering hard questions with
    a visible chain of thought. STC asks short questions on two cores at ten
    tokens a second, shows no reasoning, and cannot afford to generate it.

    The markers above are copied from the GGUF's own template, and
    `tests/test_nlp.py` pins the shape so a template change in a future
    conversion is caught rather than silently degrading every answer.

    A prior assistant turn is written back *without* any reasoning, matching
    what the template itself does (`content.split('</think>')[-1]`).
    """
    parts = [system_prompt.strip()]
    for past_user, past_assistant in history:
        parts.append(f"{USER_MARK}{past_user.strip()}")
        parts.append(f"{ASSISTANT_MARK}{strip_reasoning(past_assistant)}{END_MARK}")
    parts.append(f"{USER_MARK}{user_prompt.strip()}")
    parts.append(ASSISTANT_MARK)
    prompt = "".join(parts)
    return prompt + CLOSED_THINK if suppress_thinking else prompt + "<think>\n"


def fit_history(
    history: list[tuple[str, str]],
    budget: Budget,
    *,
    reserved: int,
    counter: TokenCounter | None = None,
    max_turns: int = 6,
) -> list[tuple[str, str]]:
    """Choose how much of the conversation fits, newest first.

    Two limits, and the tighter one wins. `max_turns` is the product's: a
    conversation the application deliberately keeps short is one it can
    explain. The budget is the window's, and dropping the *oldest* exchanges
    is the only truncation that leaves a coherent conversation behind -- which
    is exactly what llama.cpp would not do if the prompt simply overflowed.
    """
    allowance = budget.input_allowance - reserved
    if allowance <= 0 or not history:
        return []

    kept: list[tuple[str, str]] = []
    for user_text, assistant_text in reversed(history[-max_turns:]):
        cost = count_tokens(user_text, counter) + count_tokens(assistant_text, counter)
        if cost > allowance:
            break
        allowance -= cost
        kept.append((user_text, assistant_text))
    kept.reverse()
    return kept


def strip_reasoning(text: str) -> str:
    """Remove a reasoning block, however it turned out to be delimited.

    Three shapes are handled because all three occur in practice: a complete
    `<think>...</think>` pair, an opening tag whose close was cut off by the
    token limit (the whole reply is reasoning and there is no answer to show),
    and a reply that begins mid-thought and closes -- which is what happens
    when the template opens the block itself.
    """
    cleaned = _THINK_BLOCK.sub("", text)
    if "</think>" in cleaned:
        cleaned = _ORPHAN_CLOSE.sub("", cleaned)
    elif "<think>" in cleaned:
        cleaned = _ORPHAN_OPEN.sub("", cleaned)
    return cleaned.strip()


def context_ceiling() -> int:
    """The conversational window, for callers that report it."""
    return MAX_CHAT_CONTEXT_TOKENS
