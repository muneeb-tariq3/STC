"""Voice capture loop and speech output.

The engine owns the microphone thread and the state machine around it. It emits
transcripts through a callback; it never routes them itself, because deciding
what a transcript *means* belongs to the command pipeline.

    IDLE -> LISTENING -> (speech detected) -> TRANSCRIBING
         -> (utterance ends) -> cleanup -> IDLE/LISTENING

**The three heavy workloads are sequential, not concurrent, and that is the
point of this file.** Previously every 250 ms of audio went into Kaldi whether
anyone had spoken or not, and the speech model stayed resident — decoding
silence — while the language model loaded underneath it. On an 8 GB machine
those two want ~50 MB and ~2 GB at the same moment, for no reason.

Now:

* :class:`~stc.voice.vad.Vad` gates everything. It is the only continuously
  running stage, and it is arithmetic over a 30 ms frame;
* the speech model is loaded on **detected speech**, not on `start_listening`;
* at the end of each utterance the PCM buffers are dropped and the decoder is
  reset, so nothing carries over into the next sentence;
* before the language model runs, :meth:`VoiceEngine.release_for_inference`
  tears the whole audio path down — stream closed, model released, buffers
  gone — so the two never occupy memory together.

With the wake word enabled, capture still runs continuously but transcripts are
discarded until the wake word appears. The audio buffer is bounded and is never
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
from stc.voice.vad import Vad, VadEvent

_log = get_logger("voice.engine")


class VoiceState(str, Enum):
    UNAVAILABLE = "unavailable"
    IDLE = "idle"
    LISTENING = "listening"
    ERROR = "error"


class VoiceActivity(str, Enum):
    """Where in the sequence the audio path is.

    Separate from :class:`VoiceState`, which the shell's microphone button and
    docked pill already bind to. Adding values there would have changed what
    existing UI shows; this is additive and read only by the assistant guide.
    """

    IDLE = "idle"
    LISTENING = "listening"
    """Capture running, VAD in silence. No speech model loaded."""

    TRANSCRIBING = "transcribing"
    """Speech detected; audio is going into the recognizer."""

    RELEASED = "released"
    """Torn down deliberately so the language model can have the memory."""


TranscriptCallback = Callable[[RecognitionResult], None]
StateCallback = Callable[[VoiceState], None]
ActivityCallback = Callable[[VoiceActivity], None]


class VoiceEngine:
    def __init__(
        self,
        config: VoiceConfig,
        models_dir: Path,
        on_transcript: TranscriptCallback,
        on_state: StateCallback | None = None,
        on_activity: ActivityCallback | None = None,
    ) -> None:
        self._config = config
        self._recognizer = Recognizer(models_dir / config.model_id, config.sample_rate)
        self._on_transcript = on_transcript
        self._on_state = on_state
        self._on_activity = on_activity

        self._state = VoiceState.IDLE
        self._activity = VoiceActivity.IDLE
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._awake = not config.wake_word_enabled
        self._vad = Vad(config.sample_rate)
        # Guards teardown, which can be called from the command pipeline's
        # worker thread while the capture thread is mid-frame.
        self._lock = threading.RLock()

    @property
    def state(self) -> VoiceState:
        return self._state

    @property
    def activity(self) -> VoiceActivity:
        return self._activity

    @property
    def speech_model_loaded(self) -> bool:
        """Whether Kaldi is resident right now.

        Worth exposing because the answer is usually *no* even while listening:
        the model loads on detected speech and is released again at teardown.
        """
        return self._recognizer.is_loaded

    def is_installed(self) -> bool:
        return self._recognizer.is_installed()

    # --- control -------------------------------------------------------------

    def start_listening(self) -> None:
        """Begin capture. Idempotent.

        Note what this does *not* do: load the speech model. That happens when
        the VAD hears something, so a microphone left on in a quiet room costs
        a thread and a 9.6 KB ring buffer rather than 50 MB of Kaldi.
        """
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            if not self.is_installed():
                self._set_state(VoiceState.UNAVAILABLE)
                raise VoiceError("The speech model isn't installed yet.")

            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="stc-voice", daemon=True)
            self._thread.start()

    def stop_listening(self) -> None:
        """End capture, release the microphone, and release the speech model.

        Releasing the model here is the change from "stop listening" merely
        pausing: previously turning voice off left the acoustic model resident
        for the rest of the session, so a user who tried voice once and turned
        it off paid ~50 MB until they quit.
        """
        self._teardown(reason="stopped")
        self._awake = not self._config.wake_word_enabled
        self._set_state(VoiceState.IDLE)
        self._set_activity(VoiceActivity.IDLE)

    def release_for_inference(self) -> bool:
        """The memory boundary in front of the language model.

        Called by the command pipeline immediately before it escalates a
        sentence to the SLM, from a worker thread. Returns True when something
        was actually released, which is what tells the caller to restart
        listening once the command is done.

        Order matters and is the whole substance of the method: stop capture,
        close the device, drop every PCM buffer, release the recognizer, and
        only then let the caller proceed. Calling `gc.collect()` while any of
        those references were still held — which is the usual way this is got
        wrong — would walk the heap and free nothing.
        """
        with self._lock:
            was_running = self._thread is not None and self._thread.is_alive()
            if not was_running and not self._recognizer.is_loaded:
                return False

        # Teardown joins the capture thread, and it is called *outside* the
        # lock on purpose. Holding it across a join is how this kind of code
        # deadlocks the first time someone adds a lock acquisition to the
        # capture loop — the joiner waits for a thread that is waiting for the
        # joiner's lock. `_teardown` takes the lock itself for the parts that
        # need it.
        self._teardown(reason="inference")
        self._set_activity(VoiceActivity.RELEASED)
        _log.info("Audio path released ahead of inference")
        return was_running

    def shutdown(self) -> None:
        self._teardown(reason="shutdown")
        self._set_state(VoiceState.IDLE)
        self._set_activity(VoiceActivity.IDLE)

    # --- teardown ------------------------------------------------------------

    def _teardown(self, *, reason: str) -> None:
        """Stop the thread and release every audio resource. Idempotent."""
        with self._lock:
            self._stop.set()
            thread = self._thread
            self._thread = None

        # Joined outside the lock: the capture thread takes it to publish state.
        if thread is not None and thread.is_alive():
            if thread is threading.current_thread():
                # Called from the capture thread's own transcript callback.
                # The loop checks the stop flag and unwinds itself; joining
                # here would deadlock on ourselves.
                _log.debug("Teardown (%s) requested from the capture thread", reason)
                return
            thread.join(timeout=2.0)
            if thread.is_alive():
                _log.warning("Capture thread did not stop within 2s (%s)", reason)

        with self._lock:
            self._vad.reset()
            self._recognizer.unload()

    # --- capture loop --------------------------------------------------------

    def _run(self) -> None:
        try:
            import sounddevice
        except ImportError:
            _log.error("sounddevice is not installed; voice capture unavailable")
            self._set_state(VoiceState.UNAVAILABLE)
            return

        frames = self._vad.frame_samples
        self._set_state(VoiceState.LISTENING)
        self._set_activity(VoiceActivity.LISTENING)
        try:
            with sounddevice.RawInputStream(
                samplerate=self._config.sample_rate,
                blocksize=frames,
                dtype="int16",
                channels=1,
            ) as stream:
                while not self._stop.is_set():
                    chunk, overflowed = stream.read(frames)
                    if overflowed:
                        # Dropped audio garbles a transcript; better to notice.
                        _log.debug("Audio input overflow")
                    # `chunk` is a CFFI buffer owned by the stream and reused
                    # on the next read. `bytes()` copies it; nothing else keeps
                    # a reference, so the copy dies with the frame unless the
                    # VAD's bounded ring adopts it.
                    self._on_frame(bytes(chunk))
        except Exception as exc:
            if self._stop.is_set():
                # Torn down underneath us on purpose; not an error.
                _log.debug("Capture ended during teardown: %s", exc)
                return
            _log.exception("Voice capture stopped")
            self._set_state(VoiceState.ERROR)
            raise VoiceError("Voice input stopped unexpectedly.", detail=str(exc)) from exc
        finally:
            self._set_state(VoiceState.IDLE)

    def _on_frame(self, frame: bytes) -> None:
        """One 30 ms frame: gate it, and only then let the decoder see it."""
        event = self._vad.accept(frame)

        if event is VadEvent.SILENCE:
            return

        if event is VadEvent.SPEECH_START:
            if not self._ensure_recognizer():
                return
            self._set_activity(VoiceActivity.TRANSCRIBING)
            # The pre-roll carries the onset the detector needed to be sure.
            # Taken, not copied: after this the frames exist only inside Vosk.
            for buffered in self._vad.take_preroll():
                self._recognizer.accept(buffered)

        if event in (VadEvent.SPEECH_START, VadEvent.SPEECH):
            if self._recognizer.is_loaded:
                partial = self._recognizer.accept(frame)
                if partial.usable and not partial.is_final:
                    self._handle(partial)
            return

        # VadEvent.SPEECH_END
        self._finish_utterance()

    def _finish_utterance(self) -> None:
        """Close out one utterance and drop everything it allocated."""
        if not self._recognizer.is_loaded:
            self._set_activity(VoiceActivity.LISTENING)
            return

        result = self._recognizer.finalize()

        # Cleanup before dispatch, not after. The transcript is a string; the
        # lattice and the PCM behind it are not, and the command about to run
        # may well be the one that loads a language model.
        self._recognizer.reset()
        self._vad.reset()
        self._set_activity(VoiceActivity.LISTENING)

        if result.usable:
            self._handle(result)

    def _ensure_recognizer(self) -> bool:
        """Load the speech model on first speech. Failure ends capture."""
        if self._recognizer.is_loaded:
            return True
        try:
            self._recognizer.load()
        except VoiceError as exc:
            _log.error("Speech model failed to load: %s", exc.detail or exc.user_message)
            self._set_state(VoiceState.ERROR)
            self._stop.set()
            return False
        return True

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

    def _set_activity(self, activity: VoiceActivity) -> None:
        if activity is self._activity:
            return
        self._activity = activity
        if self._on_activity is not None:
            self._on_activity(activity)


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

    def release(self) -> None:
        """Drop the SAPI engine, keeping the object reusable.

        Called at the memory boundary before inference. pyttsx3 holds a COM
        voice object and its driver; re-initialising costs milliseconds, and
        `say()` rebuilds it on demand, so there is nothing to lose by letting
        it go while a language model is loading.
        """
        with self._lock:
            self._engine = None

    def shutdown(self) -> None:
        self.release()
