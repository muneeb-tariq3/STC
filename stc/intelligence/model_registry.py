"""The catalogue of models STC knows how to run.

Every model STC supports is described here with the numbers that decide whether
it can run on a given machine. Adding a model is a data change, not a code
change, which is the mechanism that keeps the default model replaceable.

Weights are **not** shipped with STC and are not downloaded automatically —
see ``scripts/fetch_model.py`` and ``docs/AI_QWEN.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ModelDescriptor:
    id: str
    display_name: str
    repo: str
    """Hugging Face repository the GGUF is published in."""

    filename: str
    quantization: str
    parameters: str

    file_size_mb: int
    """On-disk size of the GGUF."""

    weights_ram_mb: int
    """Resident memory for the weights once mapped."""

    kv_cache_mb_per_1k: int
    """Additional RAM per 1K tokens of context. Context is the tunable knob
    under memory pressure precisely because this scales linearly."""

    default_context: int
    max_context: int
    supports_thinking: bool
    """True for hybrid Qwen3 models where reasoning must be explicitly
    disabled; false for the *-Instruct-2507 line, which never emits it."""

    chat_format: str
    license: str = "Apache-2.0"

    runtime_overhead_mb: int = 1850
    """ggml compute buffers, the Python runtime and llama.cpp's own arenas.

    Per-model because it is not a constant of the runtime: the compute buffers
    are sized from the model's own tensor shapes, so a 1.7B model does not pay
    a 4B model's overhead. Measured per descriptor, never assumed."""

    # Measured, not estimated. A fresh process loaded the real GGUF through
    # llama-cpp-python 0.3.18 at two context sizes and peak RSS was sampled
    # after inference (which is when the compute buffers are actually touched):
    #
    #     ctx 2048 -> 4519 MB      ctx 8192 -> 5387 MB
    #
    # Fitting those two points gives 141 MB per 1K of context and a fixed cost
    # of ~1850 MB on top of the weights. The previous figures (36 MB/1K, 220 MB
    # overhead) under-predicted an 8K load by 2.5 GB, which is the difference
    # between "fits on an 8 GB machine" and "swaps".

    def ram_estimate_mb(self, context_tokens: int) -> int:
        """Peak resident memory to expect at a given context size."""
        return int(
            self.weights_ram_mb
            + (self.kv_cache_mb_per_1k * context_tokens / 1000)
            + self.runtime_overhead_mb
        )

    def path_in(self, models_dir: Path) -> Path:
        return models_dir / self.filename


# Qwen3-4B-Instruct-2507 is the default: it is a non-hybrid instruct model, so
# it never emits reasoning traces at all. For STC's "one sentence in, small JSON
# out" workload that is strictly better than disabling thinking on the hybrid
# model, which can still spend tokens deciding not to think.
QWEN3_4B_INSTRUCT_2507 = ModelDescriptor(
    id="qwen3-4b-instruct-2507-q4_k_m",
    display_name="Qwen3-4B Instruct 2507 (Q4_K_M)",
    # Qwen publishes Instruct-2507 in safetensors only; this is the
    # most-used community GGUF conversion, same Apache-2.0 licence.
    repo="unsloth/Qwen3-4B-Instruct-2507-GGUF",
    filename="Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
    quantization="Q4_K_M",
    parameters="4B",
    file_size_mb=2385,
    weights_ram_mb=2385,
    kv_cache_mb_per_1k=141,   # measured, f16 KV over 36 layers
    default_context=8192,
    # Verified from the downloaded GGUF header (qwen3.context_length).
    # STC uses 8192 regardless: the KV cache, not the window, is the cost.
    max_context=262144,
    supports_thinking=False,
    chat_format="chatml",
    runtime_overhead_mb=1850,
)

# The hybrid Qwen3-4B, kept as a documented fallback. Thinking must be disabled
# explicitly (see prompts.THINKING_SUPPRESSION) for routine commands.
QWEN3_4B_HYBRID = ModelDescriptor(
    id="qwen3-4b-q4_k_m",
    display_name="Qwen3-4B (Q4_K_M)",
    repo="Qwen/Qwen3-4B-GGUF",
    filename="Qwen3-4B-Q4_K_M.gguf",   # official Qwen GGUF release
    quantization="Q4_K_M",
    parameters="4B",
    file_size_mb=2500,
    weights_ram_mb=2500,
    kv_cache_mb_per_1k=141,   # measured, f16 KV over 36 layers
    default_context=8192,
    max_context=32768,
    supports_thinking=True,
    chat_format="chatml",
    runtime_overhead_mb=1850,
)

# The default. Qwen3-1.7B is an instruction/chat/agent model in the same family
# as the 4B, at a third of the resident cost — and for "one sentence in, small
# JSON out" the accuracy difference is largely absorbed by the deterministic
# resolver, which answers the common phrasings without a model at all.
#
# It is a *hybrid* model, so thinking must be suppressed explicitly; see
# `prompts.THINKING_SUPPRESSION`. That is the one cost of this choice over the
# non-hybrid 4B-Instruct-2507, and it is a prompt prefix rather than a risk.
QWEN3_1_7B = ModelDescriptor(
    id="qwen3-1.7b-q4_k_m",
    display_name="Qwen3-1.7B (Q4_K_M)",
    repo="unsloth/Qwen3-1.7B-GGUF",
    filename="Qwen3-1.7B-Q4_K_M.gguf",
    quantization="Q4_K_M",
    parameters="1.7B",
    file_size_mb=1056,
    # Measured, not estimated. The real GGUF loaded through llama-cpp-python
    # 0.3.18 in a fresh process, peak working set sampled after inference:
    #
    #     ctx 512 -> 1945 MB        ctx 1024 -> 2003 MB
    #
    # Fitting those two points gives 113 MB per 1K of context and a fixed cost
    # of ~831 MB on top of the weights. The 113 agrees with the architecture
    # exactly — 28 layers x 8 KV heads x 128 head dim x 2 (K and V) x 2 bytes
    # is 112 KiB per token — which is the check that says the fit is real
    # rather than two points and a straight line.
    #
    # The previous entry here claimed 22 MB/1K. That was an estimate, it was
    # low by a factor of five, and nothing had ever loaded the file to notice.
    weights_ram_mb=1056,
    kv_cache_mb_per_1k=113,
    runtime_overhead_mb=831,
    default_context=1024,
    # STC clamps to 1024 regardless (context_budget.MAX_CONTEXT_TOKENS). The
    # native maximum is recorded for completeness, not as an option.
    max_context=32768,
    supports_thinking=True,
    chat_format="chatml",
)

MODELS: dict[str, ModelDescriptor] = {
    model.id: model
    for model in (QWEN3_4B_INSTRUCT_2507, QWEN3_4B_HYBRID, QWEN3_1_7B)
}

DEFAULT_MODEL_ID = QWEN3_1_7B.id
"""Qwen3-1.7B. The 4B models remain in the catalogue for machines with room
for them, but the default is the one that fits the 3 GB budget with the
application, the speech engine and the operating system all resident."""


def describe(model_id: str) -> ModelDescriptor:
    """Look up a model, falling back to the default with a warning."""
    model = MODELS.get(model_id)
    if model is not None:
        return model
    from stc.core.logging_setup import get_logger

    get_logger("intelligence.registry").warning(
        "Unknown model id %r; falling back to %s", model_id, DEFAULT_MODEL_ID
    )
    return MODELS[DEFAULT_MODEL_ID]


def installed(models_dir: Path) -> list[ModelDescriptor]:
    """Models whose weights are present on this machine."""
    return [m for m in MODELS.values() if m.path_in(models_dir).exists()]
