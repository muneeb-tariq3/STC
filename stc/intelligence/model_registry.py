"""The catalogue of models STC knows how to run.

Every model STC supports is described here with the numbers that decide whether
it can run on a given machine. Adding a model is a data change, not a code
change, which is the mechanism that keeps the default model replaceable.

Weights are **not** shipped with STC and are not downloaded automatically —
see ``scripts/fetch_model.py`` and ``docs/AI_QWEN.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class ModelRole(str, Enum):
    """What a model is for. STC runs at most one of each, and normally none.

    The two roles are not interchangeable and never share an instance: the
    assistant model turns a sentence into an `Intent` and stops, while the
    chatbot model writes prose and can reach nothing at all. Keeping the
    distinction in the type is what makes "which model is loaded, and why" a
    question with exactly one answer.
    """

    ASSISTANT = "assistant"
    """Intent extraction for the action pipeline."""

    CHATBOT = "chatbot"
    """Conversation, explanation and recommendation. Executes nothing."""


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
    """The prompt template. Empty means "use the template embedded in the
    GGUF", which is the right answer for any model whose template STC does not
    positively know -- forcing ChatML onto a model that wants something else
    produces confident nonsense with no error anywhere."""

    role: ModelRole = ModelRole.ASSISTANT
    """Which of STC's two jobs this model is catalogued for. A descriptor is
    only ever selected for its own role, so a chat model cannot be handed to
    the intent pipeline by editing one setting."""

    persona: str = ""
    """Which Titan persona a CHATBOT-role descriptor answers as: "fast" or
    "ultra". Empty for an ASSISTANT-role descriptor, which has no persona --
    it is never shown to the user at all. See `TITAN_PERSONAS`."""

    supports_code: bool = False
    """Whether this persona may answer with a fenced code block. Titan Fast
    trades that off for speed; a wrong-but-confident code answer from a 1.7B
    model at chat temperature is worse than a page that says to switch to
    Ultra. `ChatService` is what actually enforces this -- the flag is data,
    the refusal is behaviour."""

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

# ---------------------------------------------------------------------------
# The conversational model
# ---------------------------------------------------------------------------

# DeepSeek-R1-Distill-Qwen-1.5B is the chatbot. It is a reasoning distillation
# onto the Qwen2.5-1.5B architecture, which matters twice over: it explains and
# recommends far better than a 1.5B base model, and it emits a <think> block
# unless told otherwise. STC both asks it not to (chat_prompts) and strips one
# if it appears (responses.strip_reasoning), because on this hardware a
# reasoning trace costs more than the answer and the user never sees it.
#
# Chosen over a second Qwen for one reason: it is the smallest model in reach
# that gives a useful answer to "what is a good way to organise this project",
# which is the question the Chatbot page exists to answer. At Q4_K_M it is
# 1.1 GB of weights, so the pair is never both resident on the baseline
# machine -- which is what the arbiter enforces rather than hopes for.
DEEPSEEK_R1_DISTILL_QWEN_1_5B = ModelDescriptor(
    id="deepseek-r1-distill-qwen-1.5b-q4_k_m",
    display_name="DeepSeek-R1-Distill-Qwen-1.5B (Q4_K_M)",
    repo="unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF",
    filename="DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf",
    quantization="Q4_K_M",
    parameters="1.5B",
    file_size_mb=1118,
    weights_ram_mb=1118,
    # Derived from the architecture rather than fitted to a measurement, and
    # the difference is stated rather than hidden. Qwen2.5-1.5B is 28 layers
    # with 2 KV heads of 128 dimensions, so one token of KV cache costs
    # 28 x 2 x 128 x 2 (K and V) x 2 bytes = 28 KiB, i.e. ~29 MB per 1K
    # tokens. That is a quarter of Qwen3-1.7B's measured 113 MB/1K, and the
    # reason is visible in the numbers: this model has 2 KV heads where that
    # one has 8.
    #
    # The overhead is the single estimate here. It is taken from the measured
    # 831 MB of Qwen3-1.7B, which shares the 151936-token vocabulary that
    # sizes the largest compute buffer, and rounded down for the smaller
    # hidden dimension. An underestimate cannot get STC past its ceiling --
    # the resource manager measures the real process before and after every
    # load -- it can only cause a load to be attempted that a measurement
    # then has to catch.
    kv_cache_mb_per_1k=29,
    runtime_overhead_mb=800,
    default_context=2048,
    max_context=131072,
    supports_thinking=True,
    # Empty rather than "chatml": the R1 distillations ship their own template
    # inside the GGUF -- a User/Assistant pair with their own markers, not
    # ChatML roles -- and llama.cpp uses it when none is forced.
    chat_format="",
    role=ModelRole.CHATBOT,
    persona="ultra",
    supports_code=True,
    license="MIT",
)

# Titan Fast: the same Qwen3-1.7B weights as the intent model, catalogued a
# second time under the CHATBOT role. Reusing the file rather than adding a
# download is the point -- STC already has these weights on disk for Agent's
# intent pipeline, and Titan Fast is "the small model, for conversation
# instead of classification," not a third thing to fetch. A distinct id is
# what lets `describe()` keep its one rule (a descriptor is only ever chosen
# for its own role) without special-casing this one model.
QWEN3_1_7B_CHAT = ModelDescriptor(
    id="qwen3-1.7b-q4_k_m-chat",
    display_name="Qwen3-1.7B (Q4_K_M) -- chat persona",
    repo=QWEN3_1_7B.repo,
    filename=QWEN3_1_7B.filename,
    quantization=QWEN3_1_7B.quantization,
    parameters=QWEN3_1_7B.parameters,
    file_size_mb=QWEN3_1_7B.file_size_mb,
    weights_ram_mb=QWEN3_1_7B.weights_ram_mb,
    kv_cache_mb_per_1k=QWEN3_1_7B.kv_cache_mb_per_1k,
    runtime_overhead_mb=QWEN3_1_7B.runtime_overhead_mb,
    # The chat ceiling (`core.limits.clamp_chat_context`), not the intent
    # ceiling: this descriptor is only ever loaded by a `ChatModelManager`,
    # which clamps through that path regardless of `default_context` here.
    default_context=2048,
    max_context=QWEN3_1_7B.max_context,
    supports_thinking=QWEN3_1_7B.supports_thinking,
    chat_format=QWEN3_1_7B.chat_format,
    role=ModelRole.CHATBOT,
    persona="fast",
    supports_code=False,
    license=QWEN3_1_7B.license,
)


MODELS: dict[str, ModelDescriptor] = {
    model.id: model
    for model in (
        QWEN3_4B_INSTRUCT_2507, QWEN3_4B_HYBRID, QWEN3_1_7B,
        DEEPSEEK_R1_DISTILL_QWEN_1_5B, QWEN3_1_7B_CHAT,
    )
}

DEFAULT_MODEL_ID = QWEN3_1_7B.id
"""Qwen3-1.7B. The 4B models remain in the catalogue for machines with room
for them, but the default is the one that fits the 3 GB budget with the
application, the speech engine and the operating system all resident."""


DEFAULT_CHAT_MODEL_ID = QWEN3_1_7B_CHAT.id
"""The conversational default: Titan Fast. Separate from `DEFAULT_MODEL_ID`
because the fallback for an unrecognised chat model id must itself be a chat
model -- falling back to the intent-role descriptor would put a JSON-emitting
prompt behind a chat window and produce a failure that looks like a bad model
rather than a bad setting."""

DEFAULTS: dict[ModelRole, str] = {
    ModelRole.ASSISTANT: DEFAULT_MODEL_ID,
    ModelRole.CHATBOT: DEFAULT_CHAT_MODEL_ID,
}

TITAN_PERSONAS: dict[str, str] = {
    "fast": QWEN3_1_7B_CHAT.id,
    "ultra": DEEPSEEK_R1_DISTILL_QWEN_1_5B.id,
}
"""Persona name -> the CHATBOT-role model id that answers as it. The only
place these two ids are named together; a caller wanting "the model behind
Titan Ultra" asks here, never by importing a descriptor constant directly, so
the mapping stays the one thing that has to change if a persona's model does."""

DEFAULT_PERSONA = "fast"
"""Titan opens on the small, fast model. Ultra is a deliberate choice made
after a conversation has started, not the default cost of opening the page."""


def persona_for(model_id: str) -> str:
    """Which persona a CHATBOT-role model id answers as, or "" if none."""
    model = MODELS.get(model_id)
    return model.persona if model is not None else ""


def describe(model_id: str, role: ModelRole = ModelRole.ASSISTANT) -> ModelDescriptor:
    """Look up a model for a role, falling back within that role.

    A model catalogued for the other role is refused rather than accepted. The
    two prompts are not interchangeable, and the failure from crossing them is
    silent: the intent parser would receive prose and report that the model
    produced nothing usable.
    """
    from stc.core.logging_setup import get_logger

    model = MODELS.get(model_id)
    if model is not None and model.role is role:
        return model

    log = get_logger("intelligence.registry")
    if model is not None:
        log.warning(
            "Model %r is catalogued for the %s role, not %s; using %s",
            model_id, model.role.value, role.value, DEFAULTS[role],
        )
    else:
        log.warning("Unknown model id %r; falling back to %s", model_id, DEFAULTS[role])
    return MODELS[DEFAULTS[role]]


def for_role(role: ModelRole) -> list[ModelDescriptor]:
    """Every model catalogued for a role."""
    return [model for model in MODELS.values() if model.role is role]


def installed(models_dir: Path) -> list[ModelDescriptor]:
    """Models whose weights are present on this machine."""
    return [m for m in MODELS.values() if m.path_in(models_dir).exists()]
