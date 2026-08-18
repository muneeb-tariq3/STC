"""Voice facade.

Owns the engine's lifecycle and forwards transcripts to a sink the application
supplies (in practice, the command router). It deliberately does not import the
router: keeping the dependency pointing inward means voice can be tested with a
stub sink and the router knows nothing about audio.

It also owns the **pipeline state** the assistant guide displays:

    Idle -> Listening -> Transcribing -> Processing -> Responding

The first three come from the engine, which is where the audio path actually
is. The last two are reported by the command layer through :meth:`note_stage`,
because "the model is thinking" and "the reply is being spoken" are facts about
a command, not about a microphone — and this service is the one place both are
visible at once.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from pathlib import Path

from stc.core.config import VoiceConfig
from stc.core.errors import VoiceError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.voice.engine import Speaker, VoiceActivity, VoiceEngine, VoiceState
from stc.voice.recognizer import RecognitionResult, Recognizer

_log = get_logger("services.voice")

TranscriptSink = Callable[[str], None]


class PipelineStage(str, Enum):
    """The user-facing sequence, as one value."""

    IDLE = "idle"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    PROCESSING = "processing"
    """A command is running. If it reaches the model, the audio path has
    already been released — see :meth:`release_for_inference`."""

    RESPONDING = "responding"


class VoiceService:
    def __init__(
        self,
        config: VoiceConfig,
        models_dir: Path,
        events: EventBus,
    ) -> None:
        self._config = config
        self._models_dir = models_dir
        self._events = events
        self._sink: TranscriptSink | None = None
        self._engine: VoiceEngine | None = None
        self._speaker = Speaker(rate=config.tts_rate)
        self._stage = PipelineStage.IDLE
        self._resume_after_inference = False
        """Set when the audio path was torn down for the model's benefit, so
        the command layer knows to put it back afterwards — and so that a user
        who had voice *off* never has it switched on by a typed command."""

    def set_sink(self, sink: TranscriptSink) -> None:
        """Register where final transcripts go. Wired once during startup."""
        self._sink = sink

    # --- availability --------------------------------------------------------

    def is_installed(self) -> bool:
        """Whether the speech model is present.

        Deliberately does *not* build the engine: the shell asks this on every
        launch to decide whether to show the microphone, and a user who never
        turns voice on should never cause an engine — or its capture thread —
        to exist. A bare recognizer knows where the model lives and costs a
        directory probe.
        """
        if self._engine is not None:
            return self._engine.is_installed()
        return Recognizer(
            self._models_dir / self._config.model_id, self._config.sample_rate
        ).is_installed()

    def status(self) -> dict[str, object]:
        engine = self._engine
        return {
            "enabled": self._config.enabled,
            "installed": self.is_installed(),
            # Unchanged, and deliberately so: the shell's microphone button and
            # the docked pill bind to this. `pipeline` and `activity` below are
            # additive.
            "state": (engine.state if engine else VoiceState.IDLE).value,
            "activity": (engine.activity if engine else VoiceActivity.IDLE).value,
            "pipeline": self._stage.value,
            "sttLoaded": engine is not None and engine.speech_model_loaded,
            "wakeWord": self._config.wake_word,
            "wakeWordEnabled": self._config.wake_word_enabled,
            "modelId": self._config.model_id,
        }

    # --- control -------------------------------------------------------------

    def start(self) -> None:
        """Begin listening. Raises VoiceError when unavailable."""
        if not self._config.enabled:
            raise VoiceError("Voice control is switched off.")
        engine = self._ensure_engine()
        engine.start_listening()
        self._events.publish(Event.VOICE_LISTENING, source="voice_service")

    def stop(self) -> None:
        if self._engine is not None:
            self._engine.stop_listening()
        self._resume_after_inference = False
        self._set_stage(PipelineStage.IDLE)
        self._events.publish(Event.VOICE_STOPPED, source="voice_service")

    def toggle(self) -> bool:
        """Flip listening on/off. Returns the new listening state."""
        if self._engine is not None and self._engine.state is VoiceState.LISTENING:
            self.stop()
            return False
        self.start()
        return True

    def speak(self, text: str) -> None:
        """Say a reply, if spoken replies are enabled."""
        if self._config.tts_enabled and text.strip():
            self._speaker.say(text)

    # --- the memory boundary -------------------------------------------------

    def release_for_inference(self) -> None:
        """Release every audio resource before the language model runs.

        Wired to the router's escalation hook in `stc.app`, and therefore
        called on a worker thread at the exact moment a sentence is about to
        reach the SLM — which is the only moment at which holding a speech
        model, a microphone stream and a set of PCM buffers actually costs
        anything.

        It is not called for the common case. A command the deterministic
        resolver answers never escalates, so an ordinary "open chrome" spoken
        aloud leaves the microphone exactly where it was. Tearing the audio
        path down after every utterance would make continuous listening
        useless to pay for memory that was never contended.
        """
        engine = self._engine
        if engine is None:
            return

        released = engine.release_for_inference()
        # Only remembered when something was actually torn down, so a typed
        # command cannot switch a microphone on that the user never started.
        self._resume_after_inference = released or self._resume_after_inference
        self._speaker.release()

    def resume_after_inference(self) -> None:
        """Put the audio path back, if this service is what took it away."""
        if not self._resume_after_inference:
            return
        self._resume_after_inference = False
        if not self._config.enabled:
            return
        try:
            self.start()
        except VoiceError as exc:
            _log.info("Could not resume listening: %s", exc.detail or exc.user_message)

    def note_stage(self, stage: PipelineStage) -> None:
        """Report a stage the audio path cannot see for itself."""
        if stage is PipelineStage.IDLE and self._engine is not None:
            # A command finishing does not mean the microphone stopped.
            if self._engine.state is VoiceState.LISTENING:
                stage = PipelineStage.LISTENING
        self._set_stage(stage)

    # --- internals -----------------------------------------------------------

    def _ensure_engine(self) -> VoiceEngine:
        """Build the engine on first use — never at application startup.

        Constructing it eagerly would load nothing, but it would still create
        the recognizer object and probe the model directory on every launch for
        users who never turn voice on.
        """
        if self._engine is None:
            self._engine = VoiceEngine(
                self._config,
                self._models_dir,
                on_transcript=self._on_transcript,
                on_state=self._on_state,
                on_activity=self._on_activity,
            )
        return self._engine

    def _on_transcript(self, result: RecognitionResult) -> None:
        if not result.is_final:
            self._events.publish(
                Event.VOICE_PARTIAL, source="voice_service", text=result.text
            )
            return

        _log.info("Heard: %r", result.text)
        self._events.publish(Event.VOICE_FINAL, source="voice_service", text=result.text)

        if self._sink is None:
            _log.warning("Transcript discarded: no sink registered")
            return
        try:
            self._sink(result.text)
        except Exception:
            _log.exception("Transcript sink failed")

    def _on_state(self, state: VoiceState) -> None:
        event = Event.VOICE_LISTENING if state is VoiceState.LISTENING else Event.VOICE_STOPPED
        self._events.publish(event, source="voice_service", state=state.value)

    def _on_activity(self, activity: VoiceActivity) -> None:
        """Mirror the engine's audio-path state into the pipeline stage.

        Only while no command is running: a transcript that is already being
        processed must not be relabelled "listening" because the microphone
        went back to waiting for the next one.
        """
        if self._stage in (PipelineStage.PROCESSING, PipelineStage.RESPONDING):
            return
        mapping = {
            VoiceActivity.IDLE: PipelineStage.IDLE,
            VoiceActivity.RELEASED: PipelineStage.PROCESSING,
            VoiceActivity.LISTENING: PipelineStage.LISTENING,
            VoiceActivity.TRANSCRIBING: PipelineStage.TRANSCRIBING,
        }
        self._set_stage(mapping[activity])

    def _set_stage(self, stage: PipelineStage) -> None:
        if stage is self._stage:
            return
        self._stage = stage
        self._events.publish(
            Event.VOICE_PIPELINE, source="voice_service", stage=stage.value
        )

    def shutdown(self) -> None:
        if self._engine is not None:
            self._engine.shutdown()
        self._speaker.shutdown()
