"""Offline speech recognition.

Vosk is the engine: it is Apache-2.0, runs entirely offline, needs no GPU, and
its small English model is ~50 MB — an order of magnitude less than the SLM,
which is what makes always-on listening viable on an 8 GB machine.

Like the SLM, the import is deferred so STC runs normally when the voice extra
was never installed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from stc.core.errors import VoiceError
from stc.core.logging_setup import get_logger

_log = get_logger("voice.recognizer")


@dataclass(frozen=True, slots=True)
class RecognitionResult:
    text: str
    is_final: bool
    confidence: float = 0.0

    @property
    def usable(self) -> bool:
        return bool(self.text.strip())


class Recognizer:
    """Streaming speech-to-text over 16 kHz mono PCM."""

    def __init__(self, model_dir: Path, sample_rate: int = 16000) -> None:
        self._model_dir = model_dir
        self._sample_rate = sample_rate
        self._model: object | None = None
        self._recognizer: object | None = None

    @property
    def is_loaded(self) -> bool:
        return self._recognizer is not None

    def is_installed(self) -> bool:
        return self._model_dir.is_dir() and any(self._model_dir.iterdir())

    def load(self) -> None:
        """Load the acoustic model. Blocking; call from a worker thread."""
        if self._recognizer is not None:
            return
        if not self.is_installed():
            raise VoiceError(
                "The speech model isn't installed yet.",
                detail=f"missing Vosk model at {self._model_dir}",
            )

        try:
            from vosk import KaldiRecognizer, Model, SetLogLevel
        except ImportError as exc:
            raise VoiceError(
                "Voice input isn't installed on this machine.",
                detail="vosk is not available",
            ) from exc

        SetLogLevel(-1)  # Vosk is extremely chatty on stdout otherwise
        try:
            self._model = Model(str(self._model_dir))
            self._recognizer = KaldiRecognizer(self._model, self._sample_rate)
            self._recognizer.SetWords(False)  # word timings are not needed
        except Exception as exc:
            raise VoiceError(
                "The speech engine couldn't start.", detail=str(exc)
            ) from exc
        _log.info("Speech model loaded from %s", self._model_dir)

    def accept(self, pcm_chunk: bytes) -> RecognitionResult:
        """Feed one audio chunk and read back partial or final text."""
        if self._recognizer is None:
            raise VoiceError(detail="accept() before load()")

        try:
            if self._recognizer.AcceptWaveform(pcm_chunk):  # type: ignore[attr-defined]
                payload = json.loads(self._recognizer.Result())  # type: ignore[attr-defined]
                return RecognitionResult(payload.get("text", ""), is_final=True)
            payload = json.loads(self._recognizer.PartialResult())  # type: ignore[attr-defined]
            return RecognitionResult(payload.get("partial", ""), is_final=False)
        except Exception as exc:
            raise VoiceError("I lost the audio stream.", detail=str(exc)) from exc

    def finalize(self) -> RecognitionResult:
        """Flush the recognizer at the end of an utterance."""
        if self._recognizer is None:
            return RecognitionResult("", is_final=True)
        try:
            payload = json.loads(self._recognizer.FinalResult())  # type: ignore[attr-defined]
        except Exception:
            return RecognitionResult("", is_final=True)
        return RecognitionResult(payload.get("text", ""), is_final=True)

    def reset(self) -> None:
        """Drop decoder state between utterances, keeping the model mapped.

        Kaldi's lattice grows for the length of an utterance. Finalizing reads
        it; this discards it, so the next sentence starts from nothing rather
        than from whatever the last one left behind. Cheap — no reload.
        """
        if self._recognizer is None:
            return
        try:
            self._recognizer.Reset()  # type: ignore[attr-defined]
        except Exception:
            # Older Vosk builds have no Reset. Rebuilding the recognizer around
            # the already-loaded model achieves the same thing and still does
            # not re-read 50 MB from disk.
            try:
                from vosk import KaldiRecognizer

                self._recognizer = KaldiRecognizer(self._model, self._sample_rate)
                self._recognizer.SetWords(False)
            except Exception:
                _log.warning("Could not reset the recognizer", exc_info=True)

    def unload(self) -> None:
        """Release the acoustic model and the decoder.

        Vosk exposes no explicit `close`, so release is by reference count —
        which means dropping *both* names matters, and dropping them in this
        order matters too: the recognizer holds the model, so clearing the
        model first would leave it alive behind the recognizer.

        The collect is here rather than left to the next natural cycle because
        this is a memory boundary: the caller is about to load a language
        model, and ~50 MB of Kaldi that Python has not got round to freeing is
        50 MB the model cannot have.
        """
        if self._recognizer is None and self._model is None:
            return
        self._recognizer = None
        self._model = None

        import gc

        gc.collect()
        _log.info("Speech model released")
