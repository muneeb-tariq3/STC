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
