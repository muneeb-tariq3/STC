"""Product-wide ceilings.

These are limits the whole application agrees on, so they live in `core` —
which imports nothing and is imported by everything. That placement is not
tidiness: the context ceiling is needed by the resource policy (`stc.runtime`),
by the model layer (`stc.intelligence`) and by the configuration
(`stc.core.config`), and putting it in any one of those made the other two
import it sideways. The first attempt put it in `stc.intelligence` and produced
a genuine import cycle — `intelligence` imports `runtime.policy`, which then
imported `intelligence` back.

A limit that everything depends on belongs beneath everything.
"""

from __future__ import annotations

MAX_CONTEXT_TOKENS = 1024
"""Hard ceiling on the model's context window. **Nothing may raise this.**

The KV cache is the one allocation in STC that scales without bound, and
parsing one sentence into one small JSON object has no honest use for more
than this. :func:`clamp_context` is the only path by which a context size
reaches llama.cpp, so a settings file, an environment variable or a resource
policy can lower the window and cannot raise it.
"""

MIN_CONTEXT_TOKENS = 256
"""Below this a prompt cannot carry the action catalogue at all, so a load at
a smaller window would be worse than no load."""


def clamp_context(requested: int) -> int:
    """The only path by which a context size reaches the runtime.

    Zero or negative means "unset", which resolves to the ceiling rather than
    to nothing — a missing setting should give the documented default, not an
    unusable window.
    """
    if requested <= 0:
        return MAX_CONTEXT_TOKENS
    return max(MIN_CONTEXT_TOKENS, min(int(requested), MAX_CONTEXT_TOKENS))


MAX_CHAT_CONTEXT_TOKENS = 2048
"""Hard ceiling on the *conversational* window. Also unraisable.

A second ceiling rather than a larger single one, because the two workloads
are not the same shape and sharing a number would mean the looser of them
setting the limit for both. Intent parsing is one sentence in and one small
JSON object out, and 1024 tokens is generous for it. A conversation carries
the last few turns, and at 1024 it would spend its whole window on history and
answer from a truncated brief.

The extra 1024 tokens cost about 30 MB of KV cache on the conversational model
— its architecture is 2 KV heads over 28 layers, i.e. ~28 KB per token — which
is a rounding error next to the weights. That measured cheapness is the whole
justification; if the number were expensive the answer would have been to
shorten the history instead.
"""


def clamp_chat_context(requested: int) -> int:
    """The only path by which a conversational context size reaches a runtime."""
    if requested <= 0:
        return MAX_CHAT_CONTEXT_TOKENS
    return max(MIN_CONTEXT_TOKENS, min(int(requested), MAX_CHAT_CONTEXT_TOKENS))
