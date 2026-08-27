"""Titan Fast / Titan Ultra: persona switching and the code-capability gate.

Both personas answer through the same `ChatService`; only the descriptor
behind `ChatModelManager` changes. These tests drive that switch directly,
with a stub runtime standing in for llama.cpp, and check the two guarantees
PART 1 asks for: switching never happens mid-generation, and a fenced code
block from Titan Fast never reaches the user as code.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from stc.core.config import ChatConfig, IntelligenceConfig, ResourceConfig
from stc.core.events import EventBus
from stc.intelligence.model_manager import ChatModelManager
from stc.intelligence.model_registry import TITAN_PERSONAS
from stc.intelligence.runtime import GenerationResult
from stc.nlp.pipeline import NlpPipeline
from stc.runtime.monitor import ResourceMonitor
from stc.runtime.policy import ResourcePolicy
from stc.services.chat_service import CODE_DECLINED_REPLIES, CODE_FENCE, ChatService


class StubRuntime:
    """A model that loads instantly and answers with whatever was queued."""

    def __init__(self) -> None:
        self.loaded = False
        self.next_reply = "A short conversational answer."

    @property
    def is_loaded(self) -> bool:
        return self.loaded

    def load(self, path, descriptor, *, context_tokens: int, threads: int) -> None:
        self.loaded = True

    def generate(self, request) -> GenerationResult:
        return GenerationResult(text=self.next_reply, tokens_generated=8)

    def unload(self) -> None:
        self.loaded = False

    def count_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)

    def describe(self) -> dict[str, object]:
        return {"backend": "stub"}


@pytest.fixture()
def chat(tmp_path: Path):
    config = ChatConfig(model_id=TITAN_PERSONAS["fast"])
    events = EventBus()
    monitor = ResourceMonitor()
    policy = ResourcePolicy(monitor, ResourceConfig(), IntelligenceConfig())
    runtime = StubRuntime()
    manager = ChatModelManager(config, tmp_path, policy, events, runtime=runtime)

    # Both personas' weights "exist" as far as the manager can tell -- the
    # stub runtime never reads the file, so an empty placeholder is enough.
    from stc.intelligence.model_registry import MODELS, ModelRole

    for descriptor in MODELS.values():
        if descriptor.role is ModelRole.CHATBOT:
            weights = descriptor.path_in(tmp_path)
            weights.parent.mkdir(parents=True, exist_ok=True)
            weights.write_bytes(b"not a model")

    service = ChatService(manager, config, pipeline=NlpPipeline())
    return service, runtime


# --- persona switching -------------------------------------------------------


def test_titan_opens_on_fast(chat):
    service, _ = chat
    assert service.persona() == "fast"
    assert service.status()["persona"] == "fast"


def test_switching_to_ultra_changes_the_active_persona(chat):
    service, _ = chat
    assert service.set_persona("ultra") is True
    assert service.persona() == "ultra"
    assert service.status()["supportsCode"] is True


def test_switching_back_to_fast_works(chat):
    service, _ = chat
    service.set_persona("ultra")
    assert service.set_persona("fast") is True
    assert service.persona() == "fast"
    assert service.status()["supportsCode"] is False


def test_an_unrecognised_persona_is_refused(chat):
    service, _ = chat
    assert service.set_persona("super-ultra") is False
    assert service.persona() == "fast"


def test_switching_is_refused_mid_generation(chat):
    service, _ = chat

    # `is_busy` is driven by `_inference_depth`, raised only inside a real
    # `generate()` call. Simulating "a reply is in flight" without actually
    # threading one is exactly what the manager's own lock-holding pattern
    # is for: hold the model lock the way `generate` does.
    manager = service._manager  # noqa: SLF001 -- testing the collaboration directly
    manager._inference_depth = 1  # noqa: SLF001
    try:
        assert service.set_persona("ultra") is False
        assert service.persona() == "fast"
    finally:
        manager._inference_depth = 0  # noqa: SLF001


# --- code capability gate -----------------------------------------------------


def test_fast_never_shows_a_code_block(chat):
    service, runtime = chat
    assert service.persona() == "fast"
    runtime.next_reply = "Sure, try this:\n```python\nprint('hi')\n```\nThat should do it."

    reply = service.reply("why would this loop not terminate")

    assert reply.source == "capability_denied"
    assert CODE_FENCE not in reply.text
    assert reply.text in CODE_DECLINED_REPLIES
    assert reply.used_model is True


def test_fast_answers_normally_when_no_code_is_involved(chat):
    service, runtime = chat
    runtime.next_reply = "Break it into three smaller tasks with their own dates."

    reply = service.reply("how should i organise this project")

    assert reply.source == "model"
    assert reply.text == runtime.next_reply


def test_ultra_may_answer_with_code(chat):
    service, runtime = chat
    service.set_persona("ultra")
    runtime.next_reply = "```python\ndef add(a, b):\n    return a + b\n```"

    reply = service.reply("write a function that adds two numbers")

    assert reply.source == "model"
    assert CODE_FENCE in reply.text


def test_declined_replies_vary_rather_than_repeating(chat):
    service, runtime = chat
    seen = []
    for i in range(len(CODE_DECLINED_REPLIES)):
        runtime.next_reply = f"```\ncode {i}\n```"
        reply = service.reply(f"why does attempt number {i} need a script")
        seen.append(reply.text)

    # Not every reply need be unique in general, but consecutive declines in
    # one conversation must not repeat the same sentence back to back.
    for earlier, later in zip(seen, seen[1:], strict=False):
        assert earlier != later
