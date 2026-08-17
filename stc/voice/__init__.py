"""Offline speech.

Audio never leaves the machine. Recognition runs locally through Vosk, and
spoken replies use the Windows speech engine already present on the system.

The boundary is narrow on purpose: this package turns sound into **text**, and
text into sound. It has no idea what a task is, never calls a service, and
never decides that something should happen. Recognised text goes to the command
router exactly like typed text, and passes through the same validator.

    microphone -> recognizer -> transcript -> CommandRouter -> ...

Nothing here is imported unless voice is switched on.
"""

from stc.voice.engine import VoiceEngine, VoiceState
from stc.voice.recognizer import RecognitionResult, Recognizer

__all__ = ["RecognitionResult", "Recognizer", "VoiceEngine", "VoiceState"]
