"""Tests for the local SLM layer.

These run without any model weights. A stub runtime stands in for llama.cpp,
which is exactly what the `SlmRuntime` seam exists for — and proves the seam
is real rather than notional.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from stc.commands.validator import IntentValidator
from stc.commands.vocabulary import Action
from stc.core.config import IntelligenceConfig, ResourceConfig
from stc.core.errors import UnsafeCommandError
from stc.core.events import EventBus
from stc.intelligence.context_budget import MAX_CONTEXT_TOKENS
from stc.intelligence.model_manager import ModelManager, ModelState
from stc.intelligence.model_registry import MODELS, describe
from stc.intelligence.prompts import build_system_prompt
from stc.intelligence.responses import ResponseComposer
from stc.intelligence.runtime import GenerationRequest, GenerationResult
from stc.intelligence.schema import extract_json_object, parse_model_output
from stc.runtime.monitor import ResourceMonitor
from stc.runtime.policy import ResourceMode, ResourcePolicy
from stc.services.intelligence_service import IntelligenceService


class StubRuntime:
    """A SlmRuntime that returns canned text."""

    def __init__(self, response: str = '{"intent":"UNKNOWN","entities":{},"confidence":0}'):
        self.response = response
        self.loaded = False
        self.load_calls = 0

    @property
    def is_loaded(self) -> bool:
        return self.loaded

    def load(self, model_path, descriptor, *, context_tokens, threads):
        self.loaded = True
        self.load_calls += 1
        self.context_tokens = context_tokens

    def generate(self, request: GenerationRequest) -> GenerationResult:
        return GenerationResult(text=self.response, tokens_generated=20, duration_ms=5)

    def unload(self) -> None:
        self.loaded = False

    def describe(self) -> dict:
        return {"loaded": self.loaded, "backend": "stub"}


# --- output parsing ---------------------------------------------------------

@pytest.mark.parametrize("raw,expected_intent", [
    ('{"intent":"CREATE_TASK","entities":{"title":"X"},"confidence":0.9}', "CREATE_TASK"),
    ('```json\n{"intent":"LIST_TASKS","entities":{},"confidence":0.8}\n```', "LIST_TASKS"),
    ('Sure! {"intent":"NAVIGATE","entities":{"target":"tasks"},"confidence":0.7}', "NAVIGATE"),
    ('<think>hmm</think>{"intent":"CANCEL","entities":{},"confidence":1}', "CANCEL"),
    ('{"action":"CREATE_NOTE","args":{"body":"hi"}}', "CREATE_NOTE"),
    ('total nonsense, no json here', "UNKNOWN"),
    ('', "UNKNOWN"),
])
def test_parses_realistic_model_output(raw, expected_intent):
    assert parse_model_output(raw)["intent"] == expected_intent


def test_braces_inside_strings_do_not_end_the_object():
    raw = '{"intent":"CREATE_TASK","entities":{"title":"fix the {weird} bug"},"confidence":0.9}'
    payload = parse_model_output(raw)
    assert payload["entities"]["title"] == "fix the {weird} bug"


def test_extract_returns_none_when_absent():
    assert extract_json_object("no object at all") is None


def test_malformed_output_cannot_reach_execution():
    """The end-to-end guarantee: garbage in, rejection out — never an action."""
    payload = parse_model_output("I will now delete everything!")
    from stc.commands.intent import Intent

    intent = Intent.from_model_payload(payload)
    assert intent.action is Action.UNKNOWN
    with pytest.raises(UnsafeCommandError):
        IntentValidator().validate(intent)


# --- prompt -----------------------------------------------------------------

def test_prompt_lists_only_model_allowed_actions():
    prompt = build_system_prompt()
    assert "CREATE_TASK" in prompt
    # CHANGE_SETTING is model_allowed=False and must never be offered.
    assert "CHANGE_SETTING" not in prompt


def test_prompt_carries_today_so_relative_dates_resolve():
    from datetime import date

    assert date.today().isoformat() in build_system_prompt()


# --- lifecycle --------------------------------------------------------------

class PermissivePolicy(ResourcePolicy):
    """A policy that always allows loading.

    Lifecycle tests must not depend on how much RAM the machine running them
    happens to have free — that made them pass or fail by coincidence. The
    real policy's decisions are covered separately, below.
    """

    def may_load_model(self):
        from stc.runtime.policy import LoadDecision

        return LoadDecision(True, 8192, "")

    def should_unload(self) -> bool:
        return False

    def recommended_threads(self) -> int:
        return 1


def _manager(tmp_path: Path, runtime: StubRuntime, **overrides) -> ModelManager:
    config = IntelligenceConfig(**overrides)
    policy = PermissivePolicy(ResourceMonitor(), ResourceConfig(), config)
    return ModelManager(config, tmp_path, policy, EventBus(), runtime=runtime)


def test_absent_weights_means_unavailable(tmp_path):
    manager = _manager(tmp_path, StubRuntime())
    assert manager.is_installed() is False
    assert manager.ensure_loaded() is False
    assert manager.state is ModelState.UNAVAILABLE


def test_loads_once_and_unloads_when_idle(tmp_path):
    descriptor = describe(IntelligenceConfig().model_id)
    (tmp_path / descriptor.filename).write_bytes(b"not a real gguf")

    runtime = StubRuntime()
    manager = _manager(tmp_path, runtime, idle_unload_seconds=0)

    assert manager.ensure_loaded() is True
    assert manager.state is ModelState.READY
    assert manager.ensure_loaded() is True
    assert runtime.load_calls == 1, "model reloaded when it was already resident"

    manager.tick()  # idle timeout is 0, so this must release it
    assert manager.state is ModelState.ABSENT
    assert runtime.is_loaded is False


def test_output_tokens_are_capped(tmp_path):
    descriptor = describe(IntelligenceConfig().model_id)
    (tmp_path / descriptor.filename).write_bytes(b"stub")
    manager = _manager(tmp_path, StubRuntime(), max_output_tokens=64)

    request = GenerationRequest(system_prompt="s", user_prompt="u", max_tokens=100_000)
    manager.generate(request)
    assert request.max_tokens == 64


def test_service_degrades_instead_of_raising(tmp_path):
    """No weights installed: interpret() must return UNKNOWN, not blow up."""
    config = IntelligenceConfig()
    manager = _manager(tmp_path, StubRuntime())
    service = IntelligenceService(manager, config)

    assert service.is_available() is False
    assert service.interpret("do the thing").action is Action.UNKNOWN


# --- resource policy --------------------------------------------------------

def test_the_context_ceiling_holds_whatever_the_mode():
    """1024 is a ceiling, not a default, so no mode may exceed it.

    This test used to assert that DEGRADED halves the window. It no longer
    does, and the reason is a measurement rather than a preference: at 1024
    tokens the KV cache is 58 MB of a 2003 MB load, so halving it saves under
    3% while forcing the prompt down to its lean rendering. The degradation
    ladder is now threads, then refusal, then unload — and what has to be
    guarded here is that nothing anywhere can hand out more than the ceiling.
    """
    config = IntelligenceConfig()
    policy = ResourcePolicy(ResourceMonitor(), ResourceConfig(), config)

    for mode in (ResourceMode.NORMAL, ResourceMode.DEGRADED, ResourceMode.UNKNOWN):
        policy._mode = mode
        assert policy.effective_context(8192) <= MAX_CONTEXT_TOKENS, (
            f"{mode.value} handed out more than the ceiling"
        )
        assert policy.effective_context(999_999) <= MAX_CONTEXT_TOKENS

    policy._mode = ResourceMode.NORMAL
    assert policy.effective_context(8192) == MAX_CONTEXT_TOKENS

    policy._mode = ResourceMode.CRITICAL
    assert policy.effective_context(8192) == 0, "a critical machine loads nothing"


def test_ram_estimate_matches_a_real_measured_load():
    """The estimate is the basis of the 8 GB guarantee, so it must be true.

    Measured by loading the real GGUF through llama-cpp-python 0.3.18 in a
    fresh process and sampling peak RSS after inference:

        ctx 2048 -> 4519 MB        ctx 8192 -> 5387 MB

    An earlier version of this test asserted the 8K figure was under 3500 MB.
    It passed for months against an estimate that was wrong by 2.5 GB — which
    is exactly the kind of comfortable number that puts an 8 GB machine into
    swap.
    """
    model = MODELS["qwen3-4b-instruct-2507-q4_k_m"]
    assert model.ram_estimate_mb(2048) < model.ram_estimate_mb(8192)
    assert 4400 <= model.ram_estimate_mb(2048) <= 4700, "2K estimate drifted from measurement"
    assert 5250 <= model.ram_estimate_mb(8192) <= 5550, "8K estimate drifted from measurement"


def test_the_load_gate_covers_what_a_load_actually_costs():
    """`required_free_ram_mb` and the descriptor must not drift apart.

    They did: the gate asked for 3400 MB free before permitting a load that
    needs 5387 MB. Nothing connected the two numbers, so nothing complained.
    """
    from stc.runtime.policy import REDUCED_CONTEXT_RATIO

    config = IntelligenceConfig()
    model = MODELS[config.model_id]

    full = model.ram_estimate_mb(config.context_tokens)
    reduced = model.ram_estimate_mb(config.min_context_tokens)

    assert config.required_free_ram_mb >= full, (
        f"gate admits a load at {config.required_free_ram_mb} MB free that costs {full} MB"
    )
    assert config.required_free_ram_mb * REDUCED_CONTEXT_RATIO >= reduced, (
        "the reduced-context branch admits a load bigger than it checks for"
    )


def test_a_machine_with_too_little_memory_is_refused(monkeypatch):
    """The 8 GB promise is that STC degrades, not that it always loads.

    The thresholds are derived from the config rather than written in, so this
    keeps testing the *behaviour* when a model is swapped and the numbers move.
    """
    from stc.runtime.monitor import ResourceSnapshot

    class Monitor:
        def __init__(self, available_mb: int) -> None:
            self._available = available_mb

        def sample(self, force: bool = False) -> ResourceSnapshot:
            return ResourceSnapshot(
                total_ram_mb=8192, available_ram_mb=self._available,
                used_percent=50.0, cpu_percent=10.0, process_ram_mb=150.0,
                physical_cores=2, logical_cores=4, taken_at="now",
            )

        def recommended_threads(self) -> int:
            return 2

    ai = IntelligenceConfig()
    gate = ai.required_free_ram_mb

    plenty = ResourcePolicy(Monitor(gate * 3), ResourceConfig(), ai).may_load_model()
    assert plenty.allowed and plenty.context_tokens == ai.context_tokens

    # Just inside the reduced branch: enough for a load, not for the headroom
    # a full-confidence one asks for.
    tight = ResourcePolicy(Monitor(gate - 30), ResourceConfig(), ai).may_load_model()
    assert tight.allowed, "a machine with room for a load should get one"
    assert tight.context_tokens <= MAX_CONTEXT_TOKENS

    cramped = ResourcePolicy(Monitor(gate // 2), ResourceConfig(), ai).may_load_model()
    assert not cramped.allowed, "a load that would swap must be refused"
    assert cramped.reason


# --- responses --------------------------------------------------------------

def test_greetings_vary_without_repeating():
    composer = ResponseComposer("boss")
    greetings = [composer.greeting() for _ in range(3)]
    assert len(set(greetings)) == 3, "greeting repeated within one rotation"
    assert all("boss" in g for g in greetings)


def test_greeting_omits_name_cleanly_when_unset():
    composer = ResponseComposer("")
    assert "  " not in composer.greeting()
    assert not composer.greeting().startswith(" ")
