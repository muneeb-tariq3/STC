"""Local small language model.

Qwen3-4B runs on the user's CPU, in this process, from a quantised GGUF file on
disk. Nothing is sent anywhere.

The model's job is narrow: turn a sentence STC could not parse deterministically
into a structured intent. It is not a chatbot, it does not hold a conversation,
and it does not act.

    text -> prompt -> generate -> JSON -> Intent -> (validator) -> ...

The model **stops at Intent**. It cannot call a function, run a command, touch
SQLite or reach the Windows layer, because nothing in this package is wired to
any of those things — the only export that leaves is a dataclass.

`runtime.SlmRuntime` is an interface, and `LlamaCppRuntime` is one
implementation. Swapping Qwen3-4B for a different model, or llama.cpp for a
different loader, means adding a class here and changing one registry entry.
"""

from stc.intelligence.model_manager import ModelManager, ModelState
from stc.intelligence.model_registry import MODELS, ModelDescriptor, describe
from stc.intelligence.runtime import GenerationRequest, GenerationResult, SlmRuntime

__all__ = [
    "MODELS",
    "GenerationRequest",
    "GenerationResult",
    "ModelDescriptor",
    "ModelManager",
    "ModelState",
    "SlmRuntime",
    "describe",
]
