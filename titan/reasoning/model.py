"""The one thing the reasoning loop asks of a language model.

`LanguageModel` is the seam that keeps `titan.reasoning` free of llama.cpp and
of `stc`. The engine, planner and evaluator take one of these and call
`generate(prompt)`; `stc.app` injects an adapter over the conversational model
manager, and the tests inject a scripted fake.

It is deliberately tiny: one call, a prompt in, text out. There is no tool
callback, no streaming into application code, and no way to hand the model a
reference to anything.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class LanguageModel(Protocol):
    """A blocking single-shot text model."""

    @property
    def available(self) -> bool:
        """True when `generate` could plausibly return something usable.

        Checked before every optional model call so the loop can fall back to
        deterministic behaviour rather than block on a model that is switched
        off or not installed.
        """
        ...

    def generate(self, prompt: str, *, max_tokens: int = 256) -> str:
        """Run one completion. Returns "" on any failure — never raises.

        Implementations must swallow their own errors: a model that is slow,
        out of memory or missing should degrade the answer, not crash the turn.
        """
        ...


class NullModel:
    """A model that is never available. The engine falls back to its
    deterministic path with one of these, which is what happens on a machine
    where the conversational weights were never fetched."""

    available = False

    def generate(self, prompt: str, *, max_tokens: int = 256) -> str:  # noqa: ARG002
        return ""
