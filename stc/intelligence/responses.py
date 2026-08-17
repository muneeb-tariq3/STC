"""The response system — how STC talks.

STC is an assistant, not a chatbot. Replies are short, factual and about what
just happened. There is no small talk and no personality performance.

Variation is **controlled**, not random:

* phrasings for one outcome are semantically identical, differing only in
  wording, so nothing surprising can be said;
* the same phrasing is not repeated back-to-back — a rotating cursor per
  outcome, not a dice roll, which is what stops the "hello / hello / hello"
  effect without ever producing an odd reply;
* greetings are reserved for `ASSISTANT_ACTIVATED`. Ordinary commands get an
  acknowledgement, never a hello.

The model is not involved in composing responses. Generating replies would
double inference cost for no benefit and reintroduce the risk of the model
saying something STC did not authorise.
"""

from __future__ import annotations

import threading
from datetime import datetime

from stc.commands.intent import ValidatedIntent
from stc.commands.vocabulary import Action
from stc.core.result import CommandResult, ResultStatus

# Variants per outcome. `{name}` and `{title}` are filled from the result.
_ACTIVATION_MORNING = (
    "Morning{name}.",
    "Good morning{name}. Ready when you are.",
    "Morning{name}. What's first?",
)
_ACTIVATION_AFTERNOON = (
    "Hello{name}.",
    "Hi{name}, I'm ready.",
    "Hey{name}. What do you need?",
)
_ACTIVATION_EVENING = (
    "Evening{name}.",
    "Good evening{name}.",
    "Evening{name}. Still going?",
)

_PHRASINGS: dict[str, tuple[str, ...]] = {
    "CREATE_TASK": ("Added “{title}”.", "“{title}” is on your list.", "Done — “{title}” added."),
    "UPDATE_TASK": ("Updated “{title}”.", "“{title}” is changed.", "Saved."),
    "COMPLETE_TASK": ("“{title}” is done.", "Marked “{title}” complete.", "Nice — “{title}” done."),
    "DELETE_TASK": ("Deleted “{title}”.", "“{title}” is gone."),
    "SCHEDULE_TASK": (
        "Scheduled “{title}”.", "“{title}” is on the calendar.", "Booked “{title}” in.",
    ),
    "CREATE_PROJECT": ("Created “{title}”.", "“{title}” is set up.", "New project “{title}”."),
    "UPDATE_PROJECT": ("Updated “{title}”.", "“{title}” is changed."),
    "DELETE_PROJECT": ("Deleted “{title}”.", "“{title}” is gone."),
    "CREATE_NOTE": ("Noted.", "Saved that note.", "Got it."),
    "OPEN_APPLICATION": ("Opening {title}.", "Starting {title}.", "{title} coming up."),
    "CLOSE_APPLICATION": ("Closing {title}.", "Closed {title}."),
    "OPEN_FOLDER": ("Opening {title}.", "There you go."),
    "OPEN_FILE": ("Opening {title}.", "There you go."),
    "OPEN_URL": ("Opening that.", "On its way."),
    "WEB_SEARCH": ("Searching for {title}.", "Looking that up."),
    "NAVIGATE": ("", ""),  # Navigation speaks for itself; the page just changes.
    "CONFIRM": ("", ""),  # the re-run's own reply is the answer
    "CANCEL": ("Cancelled.", "Dropped it.", "No problem."),
}

_FAILURE_PREFIX = ("", "Sorry — ", "")
"""Most failures state the problem plainly; an occasional softener keeps it
from reading like a machine, without apologising every time."""


class ResponseComposer:
    """Phrases command outcomes."""

    def __init__(self, user_name: str = "") -> None:
        self._user_name = user_name.strip()
        self._cursors: dict[str, int] = {}
        self._lock = threading.Lock()

    def set_user_name(self, name: str) -> None:
        self._user_name = (name or "").strip()

    # --- composition ---------------------------------------------------------

    def compose(self, intent: ValidatedIntent, result: CommandResult) -> str:
        """Return the text the UI should show for this outcome.

        A message a handler set deliberately (a list summary, a specific error)
        always wins; this only phrases the generic cases.
        """
        if intent.action is Action.ASSISTANT_ACTIVATED:
            return self.greeting()

        if result.status is ResultStatus.OK:
            template = self._next(intent.action.value)
            if not template:
                return result.message
            subject = self._subject(intent, result)
            phrased = template.format(title=subject, name=self._name_suffix())
            return phrased if subject or "{title}" not in template else result.message

        if result.status is ResultStatus.NEEDS_INPUT:
            # The router already wrote a specific question; don't paper over it.
            return result.message

        if result.status is ResultStatus.REJECTED:
            return result.message

        prefix = self._next("_failure", _FAILURE_PREFIX)
        return f"{prefix}{result.message}"

    def greeting(self) -> str:
        """Time-appropriate activation acknowledgement."""
        hour = datetime.now().hour
        if hour < 12:
            pool = _ACTIVATION_MORNING
        elif hour < 18:
            pool = _ACTIVATION_AFTERNOON
        else:
            pool = _ACTIVATION_EVENING
        return self._next("_activation", pool).format(name=self._name_suffix())

    # --- helpers -------------------------------------------------------------

    def _name_suffix(self) -> str:
        """" boss" / " Muneeb" / "" — always with its leading space or none."""
        return f" {self._user_name}" if self._user_name else ""

    @staticmethod
    def _subject(intent: ValidatedIntent, result: CommandResult) -> str:
        """What the sentence is about — the created title, the app opened…"""
        for key in ("title", "name", "target", "query", "task", "project"):
            value = result.data.get(key) or intent.entity(key)
            if value:
                return str(value)
        return ""

    def _next(self, key: str, pool: tuple[str, ...] | None = None) -> str:
        """Advance the rotation for `key` and return the next phrasing.

        A cursor rather than randomness: consecutive repeats are impossible,
        and the sequence is reproducible in tests.
        """
        variants = pool if pool is not None else _PHRASINGS.get(key)
        if not variants:
            return ""
        with self._lock:
            index = self._cursors.get(key, -1) + 1
            if index >= len(variants):
                index = 0
            self._cursors[key] = index
            return variants[index]
