"""Voice capture loop and speech output.

The engine owns the microphone thread and the state machine around it. It emits
transcripts through a callback; it never routes them itself, because deciding
what a transcript *means* belongs to the command pipeline.

State machine:

    IDLE -> LISTENING -> (final transcript) -> IDLE

With the wake word enabled, capture runs continuously but transcripts are
discarded until the wake word appears — the audio buffer is small and never
written to disk.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from enum import Enum
from pathlib import Path

from stc.core.config import VoiceConfig
from stc.core.errors import VoiceError
from stc.core.logging_setup import get_logger
from stc.voice.recognizer import RecognitionResult, Recognizer

_log = get_logger("voice.engine")

CHUNK_FRAMES = 4000
"""~250 ms at 16 kHz. Large enough to keep wake-ups rare, small enough that
push-to-talk feels immediate."""


class VoiceState(str, Enum):
    UNAVAILABLE = "unavailable"
    IDLE = "idle"
    LISTENING = "listening"
    ERROR = "error"


TranscriptCallback = Callable[[RecognitionResult], None]
StateCallback = Callable[[VoiceState], None]


class VoiceEngine:
    def __init__(
        self,
        config: VoiceConfig,
        models_dir: Path,
        on_transcript: TranscriptCallback,
        on_state: StateCallback | None = None,
    ) -> None:
        self._config = config
        self._recognizer = Recognizer(models_dir / config.model_id, config.sample_rate)
        self._on_transcript = on_transcript
        self._on_state = on_state

        self._state = VoiceState.IDLE
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._awake = not config.wake_word_enabled

    @property
    def state(self) -> VoiceState:
        return self._state

    def is_installed(self) -> bool:
        return self._recognizer.is_installed()

    # --- control -------------------------------------------------------------

    def start_listening(self) -> None:
        """Begin capture. Idempotent."""
        if self._thread is not None and self._thread.is_alive():
            return
        if not self.is_installed():
            self._set_state(VoiceState.UNAVAILABLE)
            raise VoiceError("The speech model isn't installed yet.")

        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="stc-voice", daemon=True)
        self._thread.start()

    def stop_listening(self) -> None:
        """End capture and release the microphone."""
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        self._thread = None
        self._awake = not self._config.wake_word_enabled
        self._set_state(VoiceState.IDLE)

    def shutdown(self) -> None:
        self.stop_listening()
        self._recognizer.unload()

    # --- capture loop --------------------------------------------------------

    def _run(self) -> None:
        try:
            import sounddevice
        except ImportError:
            _log.error("sounddevice is not installed; voice capture unavailable")
            self._set_state(VoiceState.UNAVAILABLE)
            return

        try:
            self._recognizer.load()
        except VoiceError as exc:
            _log.error("Speech model failed to load: %s", exc.detail or exc.user_message)
            self._set_state(VoiceState.ERROR)
            return

        self._set_state(VoiceState.LISTENING)
        try:
            with sounddevice.RawInputStream(
                samplerate=self._config.sample_rate,
                blocksize=CHUNK_FRAMES,
                dtype="int16",
                channels=1,
            ) as stream:
                while not self._stop.is_set():
                    chunk, overflowed = stream.read(CHUNK_FRAMES)
                    if overflowed:
                        # Dropped audio garbles a transcript; better to notice.
                        _log.debug("Audio input overflow")
                    self._handle(self._recognizer.accept(bytes(chunk)))
        except Exception as exc:
            _log.exception("Voice capture stopped")
            self._set_state(VoiceState.ERROR)
            raise VoiceError("Voice input stopped unexpectedly.", detail=str(exc)) from exc
        finally:
            self._set_state(VoiceState.IDLE)

    def _handle(self, result: RecognitionResult) -> None:
        if not result.usable:
            return

        # With the wake word on, everything before it is discarded.
        if self._config.wake_word_enabled and not self._awake:
            if self._config.wake_word.lower() not in result.text.lower():
                return
            self._awake = True

        if result.is_final:
            self._on_transcript(result)
            if self._config.wake_word_enabled:
                self._awake = False  # require the wake word again next time
        else:
            self._on_transcript(result)

    def _set_state(self, state: VoiceState) -> None:
        if state is self._state:
            return
        self._state = state
        if self._on_state is not None:
            self._on_state(state)


class Speaker:
    """Spoken replies through the Windows speech engine (SAPI5 via pyttsx3).

    Speech is best-effort: if the engine is missing or busy, the reply is still
    shown on screen. A failure to speak must never fail a command.
    """

    def __init__(self, rate: int = 180) -> None:
        self._rate = rate
        self._engine: object | None = None
        self._lock = threading.Lock()

    def say(self, text: str) -> bool:
        if not text.strip():
            return False
        with self._lock:
            engine = self._ensure_engine()
            if engine is None:
                return False
            try:
                engine.say(text)  # type: ignore[attr-defined]
                engine.runAndWait()  # type: ignore[attr-defined]
            except Exception:
                _log.warning("Text-to-speech failed", exc_info=True)
                return False
        return True

    def _ensure_engine(self) -> object | None:
        if self._engine is not None:
            return self._engine
        try:
            import pyttsx3
        except ImportError:
            _log.debug("pyttsx3 not installed; spoken replies disabled")
            return None
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", self._rate)
        except Exception:
            _log.warning("Could not initialise text-to-speech", exc_info=True)
            return None
        self._engine = engine
        return engine

    def shutdown(self) -> None:
        self._engine = None
