"""Voice facade.

Owns the engine's lifecycle and forwards transcripts to a sink the application
supplies (in practice, the command router). It deliberately does not import the
router: keeping the dependency pointing inward means voice can be tested with a
stub sink and the router knows nothing about audio.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from stc.core.config import VoiceConfig
from stc.core.errors import VoiceError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.voice.engine import Speaker, VoiceEngine, VoiceState
from stc.voice.recognizer import RecognitionResult, Recognizer

_log = get_logger("services.voice")

TranscriptSink = Callable[[str], None]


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
            "state": (engine.state if engine else VoiceState.IDLE).value,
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

    def shutdown(self) -> None:
        if self._engine is not None:
            self._engine.shutdown()
        self._speaker.shutdown()
