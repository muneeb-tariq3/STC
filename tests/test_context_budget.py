"""The 1024-token ceiling, and the arithmetic that enforces it.

A ceiling that is only a constant is a comment. These tests exist because the
failure it prevents is silent: llama.cpp does not raise when a prompt exceeds
`n_ctx`, it discards the front of it — which here would mean the rules and half
the action catalogue — and answers from the remainder. Nothing in a log, nothing
on screen, just a model that has stopped being told what it is allowed to do.

The specific regression guarded below is real. The prose prompt this codebase
shipped with measured ~1080 tokens on its own: at a 1024-token window it did
not fit *before the user had said anything*.
"""

from __future__ import annotations

import pytest

from stc.core.config import IntelligenceConfig
from stc.core.limits import MAX_CONTEXT_TOKENS, MIN_CONTEXT_TOKENS, clamp_context
from stc.intelligence.context_budget import (
    MIN_OUTPUT_TOKENS,
    SAFETY_MARGIN_TOKENS,
    count_tokens,
    estimate_tokens,
    fit,
    plan,
)
from stc.intelligence.model_registry import MODELS
from stc.intelligence.prompts import build_prompt_variants, build_user_prompt

# --- the ceiling -------------------------------------------------------------

@pytest.mark.parametrize("requested", [2048, 8192, 32768, 262144, 10**9])
def test_nothing_may_raise_the_ceiling(requested):
    assert clamp_context(requested) == MAX_CONTEXT_TOKENS


@pytest.mark.parametrize("requested", [0, -1, -10**6])
def test_an_unset_context_resolves_to_the_ceiling_not_to_nothing(requested):
    """A missing setting should give the documented default. Returning 0 here
    would produce a load with no window at all."""
    assert clamp_context(requested) == MAX_CONTEXT_TOKENS


def test_a_smaller_window_is_allowed_but_has_a_floor():
    assert clamp_context(512) == 512
    assert clamp_context(8) == MIN_CONTEXT_TOKENS


def test_the_configured_default_is_the_ceiling():
    config = IntelligenceConfig()
    assert config.context_tokens == MAX_CONTEXT_TOKENS
    assert clamp_context(config.context_tokens) == MAX_CONTEXT_TOKENS
    assert config.min_context_tokens <= MAX_CONTEXT_TOKENS


def test_a_settings_file_cannot_widen_the_window(monkeypatch, tmp_path):
    """The override path exists and is used; what it must not be able to do is
    raise the ceiling. `STC_INTELLIGENCE_CONTEXT_TOKENS=8192` should load the
    setting and still clamp."""
    monkeypatch.setenv("STC_DEV_DATA", str(tmp_path))
    monkeypatch.setenv("STC_INTELLIGENCE_CONTEXT_TOKENS", "8192")

    from stc.core import paths as paths_module

    paths_module.app_paths.cache_clear()
    from stc.core.config import load_config

    config = load_config()
    assert config.intelligence.context_tokens == 8192, "the override should be read"
    assert clamp_context(config.intelligence.context_tokens) == MAX_CONTEXT_TOKENS, (
        "…and then clamped, because the runtime only ever sees the clamped value"
    )
    paths_module.app_paths.cache_clear()


# --- dividing the window -----------------------------------------------------

def test_the_budget_reserves_output_and_template_margin():
    budget = plan(MAX_CONTEXT_TOKENS, 192)
    assert budget.context_tokens == MAX_CONTEXT_TOKENS
    assert budget.output_tokens == 192
    assert budget.input_allowance == MAX_CONTEXT_TOKENS - 192 - SAFETY_MARGIN_TOKENS
    assert budget.input_allowance + budget.output_tokens < MAX_CONTEXT_TOKENS, (
        "the allowances must not add up to the whole window"
    )


def test_the_answer_reservation_never_starves_or_dominates():
    """Too small and a legitimate answer is cut mid-string; too large and the
    catalogue it has to choose from does not fit."""
    generous = plan(MAX_CONTEXT_TOKENS, 10_000)
    assert generous.output_tokens <= MAX_CONTEXT_TOKENS // 4

    stingy = plan(MAX_CONTEXT_TOKENS, 1)
    assert stingy.output_tokens >= MIN_OUTPUT_TOKENS


def test_the_estimate_never_flatters():
    """The heuristic is used when no tokenizer is loaded, and being wrong in
    the optimistic direction is what causes silent truncation."""
    for text in ("CREATE_TASK !title ?date,time,priority", "hello there", "{}"):
        assert estimate_tokens(text) >= len(text) / 4


def test_a_broken_tokenizer_degrades_to_the_estimate():
    def explodes(_: str) -> int:
        raise RuntimeError("no tokenizer here")

    assert count_tokens("some text", explodes) == estimate_tokens("some text")


# --- the prompt actually fits ------------------------------------------------

def test_the_real_prompt_fits_the_real_window():
    """The regression this whole module exists for.

    Measured against the pessimistic estimate rather than a tokenizer, because
    that is what runs on a machine with no model loaded — the first call after
    a cold start builds its prompt before the tokenizer exists.
    """
    config = IntelligenceConfig()
    budget = plan(config.context_tokens, config.max_output_tokens)
    user = build_user_prompt("book a call with the supplier on friday", suppress_thinking=True)

    chosen, tokens = fit(
        build_prompt_variants(), budget, reserved=estimate_tokens(user)
    )

    assert tokens + estimate_tokens(user) <= budget.input_allowance
    assert tokens + estimate_tokens(user) + budget.output_tokens <= MAX_CONTEXT_TOKENS


def test_the_richest_variant_that_fits_is_the_one_chosen():
    variants = ("a" * 4000, "b" * 400, "c" * 40)
    budget = plan(MAX_CONTEXT_TOKENS, 192)

    chosen, _ = fit(variants, budget)
    assert chosen == "b" * 400, "a leaner variant was chosen than had to be"


def test_an_impossible_budget_truncates_rather_than_overflowing():
    """If even the leanest variant cannot fit, the prompt is cut on a line
    boundary and the caller is warned. Handing the runtime an oversized prompt
    would look like it worked."""
    variants = ("x" * 900 + "\n" + "y" * 900,)
    budget = plan(MIN_CONTEXT_TOKENS, MIN_OUTPUT_TOKENS)

    chosen, tokens = fit(variants, budget)
    assert tokens <= budget.input_allowance
    assert len(chosen) < len(variants[0])


def test_every_variant_still_lists_every_model_allowed_action():
    """Compaction traded prose for tokens. What it must never trade is an
    action: one the model has never seen is one it cannot emit, and the
    sentence degrades to UNKNOWN instead."""
    from stc.commands.vocabulary import MODEL_ALLOWED

    for index, variant in enumerate(build_prompt_variants()):
        for action in MODEL_ALLOWED:
            assert action.value in variant, (
                f"variant {index} dropped {action.value} from the catalogue"
            )


def test_the_compact_prompt_is_much_smaller_than_the_prose_one():
    """Pins the win, so a well-meaning return to descriptive prose fails here
    rather than in production. The prose catalogue was ~1080 tokens."""
    richest = build_prompt_variants()[0]
    assert estimate_tokens(richest) < 800, "the prompt has grown back towards the window"


# --- no conversation state ---------------------------------------------------

def test_the_prompt_does_not_grow_with_use():
    """There is no chat history, by construction.

    A rolling history would grow without limit inside a fixed window, and the
    first thing it would push out is the action catalogue. This asserts the
    property rather than the absence of a feature: build the prompt repeatedly
    and the size must not move.
    """
    budget = plan(MAX_CONTEXT_TOKENS, 192)
    sizes = set()
    for _ in range(5):
        chosen, tokens = fit(build_prompt_variants(), budget, reserved=100)
        sizes.add(tokens)
    assert len(sizes) == 1, f"the prompt changed size between calls: {sizes}"


def test_one_generation_is_exactly_one_system_and_one_user_message():
    """The request the runtime is handed carries two prompts and no history
    slot. There is nowhere for a conversation to accumulate."""
    from dataclasses import fields

    from stc.intelligence.runtime import GenerationRequest

    names = {f.name for f in fields(GenerationRequest)}
    assert "system_prompt" in names and "user_prompt" in names
    assert not names & {"messages", "history", "conversation", "context"}, (
        "a history field would make unbounded context possible"
    )


def test_a_long_sentence_is_truncated_before_it_reaches_the_window():
    from stc.intelligence.prompts import MAX_INPUT_CHARS

    prompt = build_user_prompt("word " * 5000)
    assert len(prompt) < MAX_INPUT_CHARS + 40


# --- the measured cost -------------------------------------------------------

def test_the_default_model_estimate_matches_a_real_measured_load():
    """Measured on the baseline machine (2 physical cores, 12 GB) by loading
    the real GGUF through llama-cpp-python 0.3.18 in a fresh process, peak
    working set sampled after inference:

        ctx 512 -> 1945 MB        ctx 1024 -> 2003 MB

    An estimate that drifts from this is the number the load gate trusts.
    """
    model = MODELS[IntelligenceConfig().model_id]
    assert 1900 <= model.ram_estimate_mb(512) <= 1990
    assert 1960 <= model.ram_estimate_mb(1024) <= 2050


def test_the_whole_budget_fits_the_target_envelope():
    """Application baseline plus a loaded model must sit inside ~3.2 GB.

    The measured idle application is ~150 MB resident with the window painted,
    and the speech model is released before the language model loads — so the
    peak is the model plus the application, not all three.
    """
    config = IntelligenceConfig()
    model = MODELS[config.model_id]

    application_baseline_mb = 150
    peak = model.ram_estimate_mb(config.context_tokens) + application_baseline_mb

    assert peak <= 3200, f"peak {peak} MB exceeds the 3.2 GB envelope"


def test_the_load_gate_still_covers_what_a_load_actually_costs():
    config = IntelligenceConfig()
    model = MODELS[config.model_id]
    assert config.required_free_ram_mb >= model.ram_estimate_mb(config.context_tokens)
