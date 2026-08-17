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
from stc.core.logging_setup import get_logger
from stc.intelligence.model_registry import ModelDescriptor

_log = get_logger("intelligence.runtime")


@dataclass(slots=True)
class GenerationRequest:
    """One generation. Short by construction — this is intent parsing."""

    system_prompt: str
    user_prompt: str
    max_tokens: int = 256
    temperature: float = 0.2
    top_p: float = 0.9
    stop: list[str] = field(default_factory=lambda: ["</s>", "<|im_end|>"])
    json_only: bool = True
    """Ask the runtime to constrain output to a JSON object where supported."""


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

        started = time.perf_counter()
        _log.info(
            "Loading %s (ctx=%d, threads=%d)", descriptor.display_name, context_tokens, threads
        )
        try:
            self._llm = Llama(
                model_path=str(model_path),
                n_ctx=context_tokens,
                n_threads=threads,
                n_batch=256,
                n_gpu_layers=0,      # CPU-only by design; no GPU is assumed
                use_mmap=True,       # let the OS page weights, keeping RSS down
                use_mlock=False,     # never pin: pinning on 8 GB invites OOM
                logits_all=False,
                verbose=False,
                chat_format=descriptor.chat_format,
            )
        except Exception as exc:
            raise IntelligenceError(
                "The local assistant couldn't start.",
                detail=f"{descriptor.id}: {exc}",
            ) from exc

        self._descriptor = descriptor
        self._context_tokens = context_tokens
        self._threads = threads
        _log.info("Model ready in %.1fs", time.perf_counter() - started)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if self._llm is None:
            raise ModelUnavailableError(detail="generate() before load()")

        import time

        started = time.perf_counter()
        try:
            response = self._llm.create_chat_completion(  # type: ignore[attr-defined]
                messages=[
                    {"role": "system", "content": request.system_prompt},
                    {"role": "user", "content": request.user_prompt},
                ],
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
            self._llm = None
            _log.info("Model unloaded")

    def describe(self) -> dict[str, object]:
        return {
            "loaded": self.is_loaded,
            "model": self._descriptor.display_name if self._descriptor else None,
            "contextTokens": self._context_tokens,
            "threads": self._threads,
            "backend": "llama-cpp-python",
        }
