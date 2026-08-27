"""The SLM runtime interface.

`SlmRuntime` is the seam that makes the model replaceable. It describes the
only four things STC ever asks of a model — load, generate, unload, report —
and deliberately exposes nothing else. There is no "call this tool", no
streaming callback into application code, and no way to hand the model a
reference to a service.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from stc.core.errors import IntelligenceError, ModelUnavailableError
from stc.core.limits import MAX_CHAT_CONTEXT_TOKENS, MIN_CONTEXT_TOKENS
from stc.core.logging_setup import get_logger
from stc.intelligence.model_registry import ModelDescriptor

_log = get_logger("intelligence.runtime")

BATCH_TOKENS = 256
"""Prompt-evaluation batch. Never larger than the context window."""


@dataclass(slots=True)
class GenerationRequest:
    """One generation. Short by construction."""

    system_prompt: str
    user_prompt: str
    max_tokens: int = 256
    temperature: float = 0.2
    top_p: float = 0.9
    stop: list[str] = field(default_factory=lambda: ["</s>", "<|im_end|>"])
    json_only: bool = True
    """Ask the runtime to constrain output to a JSON object where supported."""

    raw_prompt: str = ""
    """A fully-formed prompt string, bypassing the chat template.

    Empty for every ordinary call, and the chat path is the one caller that
    fills it. The reason is specific: the R1 distillation's own template opens
    an assistant turn with `<think>`, so the model spends its whole token
    budget reasoning and a 160-token answer is 160 tokens of deliberation with
    the actual reply never reached. Building the prompt ourselves lets the
    reasoning block be opened *and closed* before the model writes a word.

    See `chat_prompts.build_raw_prompt`. When set, `system_prompt`,
    `user_prompt` and `history` are ignored — they are what produced it."""

    history: tuple[tuple[str, str], ...] = ()
    """Prior (user, assistant) exchanges, oldest first.

    **Empty for every intent-parsing call, and that is a design guarantee
    rather than a habit.** `IntelligenceService` builds exactly two messages
    and never touches this field -- there is an architecture test asserting
    it -- so the context cost of the thousandth command is identical to the
    first, and no amount of use can push the action catalogue out of a
    1024-token window.

    The conversational path is the one caller that fills it, because a chatbot
    with no memory of the last sentence is not a chatbot. Its growth is bounded
    twice over, by `ChatConfig.history_turns` and by
    `chat_prompts.fit_history`, which drops the oldest exchanges rather than
    letting llama.cpp silently drop the front of the prompt."""


@dataclass(slots=True)
class GenerationResult:
    text: str
    tokens_generated: int = 0
    duration_ms: int = 0
    truncated: bool = False


@runtime_checkable
class SlmRuntime(Protocol):
    """What every model backend must provide."""

    @property
    def is_loaded(self) -> bool: ...

    def load(self, model_path: Path, descriptor: ModelDescriptor, *,
             context_tokens: int, threads: int) -> None:
        """Bring the model into memory. Blocking; call from a worker thread."""

    def generate(self, request: GenerationRequest) -> GenerationResult:
        """Run one completion. Blocking."""

    def unload(self) -> None:
        """Release all memory held by the model. Must be safe to call twice."""

    def count_tokens(self, text: str) -> int:
        """Tokens `text` costs in *this* model's vocabulary.

        The context budget is arithmetic on token counts, and a count from the
        wrong tokenizer is arithmetic on the wrong numbers. Backends that
        cannot answer raise, and the budget falls back to its character
        heuristic rather than to a confident wrong answer.
        """

    def describe(self) -> dict[str, object]:
        """Diagnostics for the Settings page."""


class LlamaCppRuntime:
    """CPU inference via ``llama-cpp-python``.

    Chosen because it runs GGUF quantisations on plain x86-64 with no GPU, no
    service to install, and no network at inference time — the only widely
    available runtime that satisfies STC's constraints on an i5-6300U.

    The import is deferred to :meth:`load` so STC starts (and the whole
    deterministic pipeline works) on machines where the AI extra was never
    installed.
    """

    def __init__(self) -> None:
        self._llm: object | None = None
        self._descriptor: ModelDescriptor | None = None
        self._context_tokens = 0
        self._threads = 0

    @property
    def is_loaded(self) -> bool:
        return self._llm is not None

    def load(
        self,
        model_path: Path,
        descriptor: ModelDescriptor,
        *,
        context_tokens: int,
        threads: int,
    ) -> None:
        if self._llm is not None:
            return

        if not model_path.exists():
            raise ModelUnavailableError(
                "The local model isn't installed yet.",
                detail=f"missing weights: {model_path}",
            )

        try:
            from llama_cpp import Llama
        except ImportError as exc:
            raise ModelUnavailableError(
                "The local assistant isn't installed on this machine.",
                detail="llama-cpp-python is not available",
            ) from exc

        import time

        # A last bound before the number becomes an allocation -- llama.cpp
        # sizes the KV cache from it without asking twice. The bound is the
        # *larger* of the two product ceilings on purpose: the per-role clamp
        # already happened in `ModelManager._clamp`, and re-applying the
        # intent model's 1024 here silently halved every conversational
        # window. That bug shipped as far as a real load reporting `ctx 2048`
        # from the manager and `contextTokens: 1024` from the runtime in the
        # same breath, which is exactly how it was caught.
        context = max(MIN_CONTEXT_TOKENS, min(int(context_tokens), MAX_CHAT_CONTEXT_TOKENS))

        # A batch larger than the window allocates compute buffers for tokens
        # that can never be resident. Prompts here are a few hundred tokens,
        # so there is nothing to gain from the larger default either.
        batch = min(BATCH_TOKENS, context)

        started = time.perf_counter()
        _log.info(
            "Loading %s (ctx=%d, batch=%d, threads=%d)",
            descriptor.display_name, context, batch, threads,
        )
        try:
            self._llm = Llama(
                model_path=str(model_path),
                n_ctx=context,
                n_threads=threads,
                # Batch and micro-batch together size the largest compute
                # buffer ggml allocates. Left at the library default they cost
                # more than the KV cache does at this window size.
                n_batch=batch,
                n_ubatch=batch,
                n_gpu_layers=0,      # CPU-only by design; no GPU is assumed
                use_mmap=True,       # let the OS page weights, keeping RSS down
                use_mlock=False,     # never pin: pinning on 8 GB invites OOM
                logits_all=False,
                verbose=False,
                # None means "use the template inside the GGUF". Forcing a
                # format onto a model that ships its own produces a prompt the
                # model was never trained on, and the only symptom is worse
                # answers -- no error, nothing in the log.
                chat_format=descriptor.chat_format or None,
            )
        except Exception as exc:
            raise IntelligenceError(
                "The local assistant couldn't start.",
                detail=f"{descriptor.id}: {exc}",
            ) from exc

        self._descriptor = descriptor
        self._context_tokens = context
        self._threads = threads
        _log.info("Model ready in %.1fs", time.perf_counter() - started)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if self._llm is None:
            raise ModelUnavailableError(detail="generate() before load()")

        import time

        if request.raw_prompt:
            return self._complete(request)

        messages: list[dict[str, str]] = [
            {"role": "system", "content": request.system_prompt}
        ]
        for past_user, past_assistant in request.history:
            messages.append({"role": "user", "content": past_user})
            messages.append({"role": "assistant", "content": past_assistant})
        messages.append({"role": "user", "content": request.user_prompt})

        started = time.perf_counter()
        try:
            response = self._llm.create_chat_completion(  # type: ignore[attr-defined]
                messages=messages,
                max_tokens=request.max_tokens,
                temperature=request.temperature,
                top_p=request.top_p,
                stop=request.stop,
                # Constrained decoding: the runtime enforces a syntactically
                # valid JSON object, so the parser never sees prose.
                response_format={"type": "json_object"} if request.json_only else None,
            )
        except Exception as exc:
            raise IntelligenceError(
                "The local assistant couldn't answer that.", detail=str(exc)
            ) from exc

        choice = response["choices"][0]
        text = (choice.get("message") or {}).get("content") or ""
        usage = response.get("usage") or {}

        return GenerationResult(
            text=text.strip(),
            tokens_generated=int(usage.get("completion_tokens", 0)),
            duration_ms=int((time.perf_counter() - started) * 1000),
            truncated=choice.get("finish_reason") == "length",
        )

    def _complete(self, request: GenerationRequest) -> GenerationResult:
        """Raw completion against a prompt we formatted ourselves."""
        import time

        started = time.perf_counter()
        try:
            response = self._llm.create_completion(  # type: ignore[union-attr]
                prompt=request.raw_prompt,
                max_tokens=request.max_tokens,
                temperature=request.temperature,
                top_p=request.top_p,
                stop=request.stop,
            )
        except Exception as exc:
            raise IntelligenceError(
                "The local assistant couldn't answer that.", detail=str(exc)
            ) from exc

        choice = response["choices"][0]
        usage = response.get("usage") or {}
        return GenerationResult(
            text=(choice.get("text") or "").strip(),
            tokens_generated=int(usage.get("completion_tokens", 0)),
            duration_ms=int((time.perf_counter() - started) * 1000),
            truncated=choice.get("finish_reason") == "length",
        )

    def count_tokens(self, text: str) -> int:
        """Exact token count in the loaded model's vocabulary.

        Raises when no model is loaded, which is the honest answer: the budget
        then uses its own estimate rather than a count from a tokenizer that
        does not exist.
        """
        if self._llm is None:
            raise ModelUnavailableError(detail="count_tokens() before load()")
        return len(self._llm.tokenize(text.encode("utf-8"), add_bos=False))  # type: ignore[attr-defined]

    def unload(self) -> None:
        if self._llm is None:
            return
        try:
            close = getattr(self._llm, "close", None)
            if callable(close):
                close()
        except Exception:
            _log.warning("Error while closing the model", exc_info=True)
        finally:
            # Dropped before the collect, not after: `gc.collect()` while this
            # attribute still referenced the Llama object would walk the heap
            # and free nothing. The collect is here rather than sprinkled
            # around the codebase because this is the one place where letting
            # go of a single Python object releases a gigabyte of native
            # allocation, and the ggml arenas are freed by the finalizer.
            self._llm = None
            import gc

            gc.collect()
            _log.info("Model unloaded")

    def describe(self) -> dict[str, object]:
        return {
            "loaded": self.is_loaded,
            "model": self._descriptor.display_name if self._descriptor else None,
            "contextTokens": self._context_tokens,
            "threads": self._threads,
            "backend": "llama-cpp-python",
        }
