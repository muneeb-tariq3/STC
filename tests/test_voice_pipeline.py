"""The sequential voice pipeline and its memory boundary.

    VAD -> STT -> cleanup -> LLM

The property under test is that those stages do not overlap. Before this
existed, the speech engine decoded every 250 ms of audio whether anyone had
spoken or not, and it stayed resident while the language model loaded
underneath it — so on an 8 GB machine the two peaks landed together for no
reason.

Nothing here needs a microphone, `sounddevice`, or Vosk: the VAD is fed
synthetic PCM, and the release boundary is exercised through fakes. That is
deliberate. A pipeline whose ordering can only be checked by speaking into a
laptop is a pipeline that is not checked.
"""

from __future__ import annotations

import math
import struct

import pytest

from stc.core.config import VoiceConfig
from stc.core.events import EventBus
from stc.services.voice_service import PipelineStage, VoiceService
from stc.voice.vad import (
    HANGOVER_FRAMES,
    MAX_UTTERANCE_FRAMES,
    ONSET_FRAMES,
    PREROLL_FRAMES,
    Vad,
    VadEvent,
)


def silence(vad: Vad) -> bytes:
    return b"\x00\x00" * vad.frame_samples


def speech(vad: Vad, amplitude: int = 9000) -> bytes:
    """A loud 300 Hz tone — comfortably above any plausible noise floor."""
    samples = [
        int(amplitude * math.sin(2 * math.pi * 300 * i / 16000))
        for i in range(vad.frame_samples)
    ]
    return struct.pack(f"<{len(samples)}h", *samples)


# --- detection ---------------------------------------------------------------

def test_silence_is_silence():
    vad = Vad()
    for _ in range(50):
        assert vad.accept(silence(vad)) is VadEvent.SILENCE
    assert not vad.in_speech


def test_speech_starts_only_after_a_sustained_onset():
    """A single loud frame is a door closing, not a sentence."""
    vad = Vad()
    for _ in range(20):
        vad.accept(silence(vad))

    for _ in range(ONSET_FRAMES - 1):
        assert vad.accept(speech(vad)) is VadEvent.SILENCE, "triggered too eagerly"
    assert vad.accept(speech(vad)) is VadEvent.SPEECH_START


def test_an_utterance_ends_after_the_hangover():
    vad = Vad()
    for _ in range(20):
        vad.accept(silence(vad))
    for _ in range(ONSET_FRAMES):
        vad.accept(speech(vad))

    assert vad.accept(speech(vad)) is VadEvent.SPEECH
    for _ in range(HANGOVER_FRAMES - 1):
        assert vad.accept(silence(vad)) is VadEvent.SPEECH
    assert vad.accept(silence(vad)) is VadEvent.SPEECH_END
    assert not vad.in_speech


def test_a_stuck_gate_cannot_hold_the_speech_engine_open_for_ever():
    """The hard cap. Without it, a noisy room is an unbounded utterance."""
    vad = Vad()
    for _ in range(ONSET_FRAMES + 2):
        vad.accept(speech(vad))

    events = [vad.accept(speech(vad)) for _ in range(MAX_UTTERANCE_FRAMES + 5)]
    assert VadEvent.SPEECH_END in events, "an utterance ran past its cap"


# --- bounded by construction -------------------------------------------------

def test_the_preroll_ring_never_grows():
    """The only audio buffer in STC, and the one thing that could accumulate.

    Ten minutes of silence at 33 frames a second is ~20,000 frames. The ring
    must still hold `PREROLL_FRAMES`.
    """
    vad = Vad()
    for _ in range(20_000):
        vad.accept(silence(vad))

    assert len(vad._preroll) <= PREROLL_FRAMES
    assert len(vad.take_preroll()) <= PREROLL_FRAMES


def test_taking_the_preroll_hands_it_over_rather_than_copying_it():
    """After the caller has fed these to the recognizer, a copy left behind
    here would be a second reference to audio already consumed."""
    vad = Vad()
    for _ in range(PREROLL_FRAMES):
        vad.accept(silence(vad))

    assert vad.take_preroll()
    assert not vad.take_preroll(), "the ring still held the frames it handed over"


def test_reset_drops_every_buffer_but_keeps_the_room():
    """The noise floor describes the room, not the utterance. Relearning it
    each time would clip the start of the next sentence."""
    vad = Vad()
    for _ in range(40):
        vad.accept(silence(vad))
    floor = vad.noise_floor
    for _ in range(ONSET_FRAMES):
        vad.accept(speech(vad))

    vad.reset()
    assert not vad.in_speech
    assert not vad.take_preroll()
    assert vad.noise_floor == pytest.approx(floor)


def test_the_ring_has_a_hard_ceiling_in_bytes():
    """Stated in bytes because that is the claim the documentation makes."""
    vad = Vad()
    for _ in range(1000):
        vad.accept(silence(vad))
    held = sum(len(frame) for frame in vad._preroll)
    assert held <= PREROLL_FRAMES * vad.frame_bytes
    assert held <= 16 * 1024, "the audio buffer is no longer negligible"


# --- the memory boundary -----------------------------------------------------

class FakeEngine:
    """Stands in for the capture thread and the speech model."""

    def __init__(self, *, running: bool = True) -> None:
        self.running = running
        self.released = 0
        self.started = 0
        from stc.voice.engine import VoiceActivity, VoiceState

        self.state = VoiceState.LISTENING if running else VoiceState.IDLE
        self.activity = VoiceActivity.LISTENING if running else VoiceActivity.IDLE
        self.speech_model_loaded = running

    def release_for_inference(self) -> bool:
        was_running = self.running
        self.running = False
        self.speech_model_loaded = False
        self.released += 1
        return was_running

    def start_listening(self) -> None:
        self.started += 1
        self.running = True

    def stop_listening(self) -> None:
        self.running = False

    def is_installed(self) -> bool:
        return True

    def shutdown(self) -> None:
        self.running = False


@pytest.fixture()
def service(tmp_path):
    config = VoiceConfig(enabled=True)
    return VoiceService(config, tmp_path, EventBus())


def test_releasing_tears_down_the_audio_path(service):
    engine = FakeEngine()
    service._engine = engine

    service.release_for_inference()

    assert engine.released == 1
    assert not engine.speech_model_loaded, "the speech model outlived the boundary"


def test_releasing_is_silent_when_voice_was_never_used(service):
    """A typed command escalating to the model must not build a voice engine
    in order to ask it to release itself."""
    service.release_for_inference()
    assert service._engine is None


def test_the_audio_path_comes_back_after_the_command(service):
    engine = FakeEngine()
    service._engine = engine

    service.release_for_inference()
    service.resume_after_inference()

    assert engine.started == 1


def test_a_typed_command_never_switches_the_microphone_on(service):
    """`resume` must be a no-op unless this service is what took the audio
    path away. Otherwise every escalated typed command would start listening.
    """
    engine = FakeEngine(running=False)
    engine.speech_model_loaded = False
    service._engine = engine

    service.release_for_inference()
    service.resume_after_inference()

    assert engine.started == 0


def test_stopping_clears_the_pending_resume(service):
    """Someone who turns voice off during a slow inference means it."""
    engine = FakeEngine()
    service._engine = engine

    service.release_for_inference()
    service.stop()
    service.resume_after_inference()

    assert engine.started == 0


def test_the_status_reports_the_stage_without_changing_the_old_one(service):
    """The shell's microphone button and docked pill bind to `state`. The new
    fields are additive; changing `state`'s vocabulary would have altered
    existing UI."""
    status = service.status()
    assert status["state"] in {"idle", "listening", "unavailable", "error"}
    assert status["pipeline"] == "idle"
    assert "sttLoaded" in status and "activity" in status


def test_the_pipeline_stage_survives_the_microphone_going_quiet(service):
    """A transcript already being processed must not be relabelled
    "listening" because the VAD went back to waiting."""
    from stc.voice.engine import VoiceActivity

    service._engine = FakeEngine()
    service.note_stage(PipelineStage.PROCESSING)
    service._on_activity(VoiceActivity.LISTENING)

    assert service.status()["pipeline"] == "processing"


# --- the ordering the router enforces ----------------------------------------

def test_audio_is_released_before_the_model_is_consulted(app_context, monkeypatch):
    """The heart of it: for a sentence no rule matches, the release must
    happen *before* `interpret`, not after and not instead."""
    order: list[str] = []

    class Intelligence:
        def is_available(self) -> bool:
            return True

        def interpret(self, raw_text: str, normalized: str = ""):
            order.append("interpret")
            from stc.commands.intent import Intent
            from stc.commands.vocabulary import Action
            from stc.models.command import CommandSource

            return Intent(
                action=Action.UNKNOWN, source=CommandSource.MODEL,
                raw_input=raw_text, normalized=normalized,
            )

    router = app_context.router
    monkeypatch.setattr(router, "_intelligence", Intelligence())
    monkeypatch.setattr(router, "_before_escalation", lambda: order.append("release"))

    router.handle_text("something no rule will ever match at all")

    assert order == ["release", "interpret"], f"wrong order: {order}"


def test_a_rule_matched_command_never_touches_the_audio_path(app_context, monkeypatch):
    """Most commands resolve in under a millisecond. Tearing the microphone
    down for those would make continuous listening useless, to pay for memory
    that was never contended."""
    called: list[str] = []
    monkeypatch.setattr(
        app_context.router, "_before_escalation", lambda: called.append("release")
    )

    app_context.router.handle_text("list my tasks")

    assert not called, "a deterministic command released the audio path"


def test_a_failure_to_release_does_not_lose_the_command(app_context, monkeypatch):
    """Releasing is housekeeping. A command must not be lost because the
    microphone declined to let go."""
    def explode() -> None:
        raise RuntimeError("device busy")

    class Intelligence:
        def is_available(self) -> bool:
            return True

        def interpret(self, raw_text: str, normalized: str = ""):
            from stc.commands.intent import Intent
            from stc.commands.vocabulary import Action
            from stc.models.command import CommandSource

            return Intent(
                action=Action.UNKNOWN, source=CommandSource.MODEL,
                raw_input=raw_text, normalized=normalized,
            )

    router = app_context.router
    monkeypatch.setattr(router, "_intelligence", Intelligence())
    monkeypatch.setattr(router, "_before_escalation", explode)

    result = router.handle_text("something no rule will ever match at all")
    assert result is not None, "the command was lost to a release failure"
