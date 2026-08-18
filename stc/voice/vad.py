"""Voice activity detection — the gate in front of the speech engine.

Without this, STC's microphone path had one workload and it was always on:
every 250 ms of audio went straight into Kaldi, whether anyone had spoken or
not. That is a decoder running continuously to discover, thirty times a second,
that the room is quiet.

The VAD is what makes the pipeline *sequential* rather than concurrent:

    silence -> (speech detected) -> STT -> (utterance ends) -> cleanup -> LLM

Speech detection is the only stage that runs continuously, and it is arithmetic
over a 30 ms frame — a sum of squares across 480 samples, about 16k
multiply-adds per second of audio. The speech model is not loaded until someone
actually says something, and the buffers below are the only place audio
accumulates at all.

**Everything here is bounded by construction.** The pre-roll is a `deque` with
a `maxlen`, so it discards its oldest frame rather than growing; the utterance
has a hard frame cap; and `reset()` drops both. There is no path by which a
long silence, a noisy room or a microphone left on overnight grows this
object's footprint — the ceiling is `PREROLL_FRAMES` frames, which is 9.6 KB.

No new dependency: `webrtcvad` would be a better detector, but an energy gate
with an adaptive noise floor is entirely adequate at deciding "is anyone
talking", and it is 100 lines rather than a wheel to install.
"""

from __future__ import annotations

from array import array
from collections import deque
from enum import Enum

from stc.core.logging_setup import get_logger

_log = get_logger("voice.vad")

FRAME_MS = 30
"""Frame length. 30 ms is the usual VAD granularity: long enough for a stable
energy estimate, short enough that speech onset is not audibly clipped."""

PREROLL_FRAMES = 10
"""~300 ms kept before detected onset, so the first syllable is not lost.

This is the *only* audio buffer in STC, and it is a bounded ring: 10 frames of
480 int16 samples is 9.6 KB, and it cannot become 9.7 KB."""

ONSET_FRAMES = 3
"""Consecutive speech frames before an utterance starts. Rejects a door
closing, a cough, a keyboard."""

HANGOVER_FRAMES = 25
"""~750 ms of silence ends an utterance. Long enough to survive the pause in
"open… Chrome", short enough not to feel unresponsive."""

MAX_UTTERANCE_FRAMES = 500
"""~15 s. A hard stop, so a stuck gate or a noisy room cannot hold the speech
engine open indefinitely."""

ABSOLUTE_FLOOR = 220.0
"""RMS below which a frame is silence regardless of the adaptive floor. Stops
a perfectly silent input from calibrating its noise floor down to zero and
then treating the first faint hiss as speech."""

TRIGGER_RATIO = 2.6
"""How far above the noise floor a frame must sit to count as speech."""

NOISE_ADAPT = 0.05
"""How fast the noise floor follows the room. Slow: a floor that adapts
quickly enough to track speech would learn to ignore it."""


class VadEvent(str, Enum):
    """What the detector concluded about the frame just fed to it."""

    SILENCE = "silence"
    """Nothing is happening. The speech engine need not exist."""

    SPEECH_START = "speech_start"
    """Onset confirmed. The caller should load the recognizer, then drain
    :meth:`Vad.take_preroll` into it before this frame."""

    SPEECH = "speech"
    """Mid-utterance. Feed the frame to the recognizer."""

    SPEECH_END = "speech_end"
    """The utterance is over. Finalize, then release."""


class Vad:
    """Energy gate with an adaptive noise floor and a bounded pre-roll."""

    def __init__(
        self,
        sample_rate: int = 16000,
        *,
        preroll_frames: int = PREROLL_FRAMES,
        onset_frames: int = ONSET_FRAMES,
        hangover_frames: int = HANGOVER_FRAMES,
        max_utterance_frames: int = MAX_UTTERANCE_FRAMES,
    ) -> None:
        self._sample_rate = sample_rate
        self._onset_frames = onset_frames
        self._hangover_frames = hangover_frames
        self._max_utterance_frames = max_utterance_frames

        # maxlen is the whole point: this ring drops its oldest frame rather
        # than growing, so there is no accumulation to audit.
        self._preroll: deque[bytes] = deque(maxlen=preroll_frames)

        self._noise_floor = ABSOLUTE_FLOOR
        self._speech_run = 0
        self._silence_run = 0
        self._in_speech = False
        self._utterance_frames = 0

    @property
    def frame_samples(self) -> int:
        """Samples per frame — the block size the caller should read."""
        return int(self._sample_rate * FRAME_MS / 1000)

    @property
    def frame_bytes(self) -> int:
        return self.frame_samples * 2  # int16 mono

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    @property
    def noise_floor(self) -> float:
        return self._noise_floor

    # --- detection -----------------------------------------------------------

    def accept(self, frame: bytes) -> VadEvent:
        """Classify one frame of 16-bit mono PCM.

        The frame is *not* retained unless it is part of the pre-roll or of a
        live utterance, and even then only by the bounded ring above.
        """
        level = self._rms(frame)
        speaking = level > max(self._noise_floor * TRIGGER_RATIO, ABSOLUTE_FLOOR)

        if not self._in_speech:
            # The floor only learns from silence. Adapting during speech would
            # teach it that speech is the background.
            if not speaking:
                self._noise_floor += NOISE_ADAPT * (level - self._noise_floor)
            self._preroll.append(frame)

            if speaking:
                self._speech_run += 1
                if self._speech_run >= self._onset_frames:
                    self._in_speech = True
                    self._speech_run = 0
                    self._silence_run = 0
                    self._utterance_frames = 0
                    return VadEvent.SPEECH_START
            else:
                self._speech_run = 0
            return VadEvent.SILENCE

        self._utterance_frames += 1
        if speaking:
            self._silence_run = 0
        else:
            self._silence_run += 1
            if self._silence_run >= self._hangover_frames:
                self._end_utterance()
                return VadEvent.SPEECH_END

        if self._utterance_frames >= self._max_utterance_frames:
            _log.debug("Utterance hit the %d-frame cap", self._max_utterance_frames)
            self._end_utterance()
            return VadEvent.SPEECH_END

        return VadEvent.SPEECH

    def take_preroll(self) -> list[bytes]:
        """Hand over the buffered onset frames and drop them.

        Taking rather than reading is deliberate: the caller feeds these to the
        recognizer, and a copy left behind here would be a second reference to
        audio that has already been consumed.
        """
        frames = list(self._preroll)
        self._preroll.clear()
        return frames

    def reset(self) -> None:
        """Drop every buffer and return to silence.

        Called at the end of each utterance and again before the model runs.
        The noise floor is kept: it describes the room, not the utterance, and
        relearning it from scratch would mean clipping the next sentence.
        """
        self._preroll.clear()
        self._speech_run = 0
        self._silence_run = 0
        self._in_speech = False
        self._utterance_frames = 0

    # --- internals -----------------------------------------------------------

    def _end_utterance(self) -> None:
        self._in_speech = False
        self._silence_run = 0
        self._speech_run = 0
        self._utterance_frames = 0
        self._preroll.clear()

    @staticmethod
    def _rms(frame: bytes) -> float:
        """Root-mean-square amplitude of one frame.

        `array` rather than a list comprehension over `struct.unpack`: it
        parses the buffer in C and produces no intermediate objects, which
        matters at 33 frames a second for as long as the microphone is on.
        """
        if not frame:
            return 0.0
        samples = array("h")
        # An odd trailing byte cannot be part of an int16 sample; dropping it
        # is correct and keeps `frombytes` from raising on a short read.
        usable = len(frame) - (len(frame) % 2)
        samples.frombytes(frame[:usable])
        if not samples:
            return 0.0
        total = 0
        for sample in samples:
            total += sample * sample
        return (total / len(samples)) ** 0.5
