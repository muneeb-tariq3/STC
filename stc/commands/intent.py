"""The structured intent — the only thing that crosses from interpretation to
execution.

Whether a command came from a click, a typed phrase, a spoken sentence or the
local model, it arrives at the validator as an :class:`Intent`. That uniformity
is what makes the safety rules enforceable in one place.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from stc.commands.vocabulary import Action, parse_action
from stc.models.command import CommandSource, InputMode


@dataclass(slots=True)
class Intent:
    """A parsed, not-yet-validated request."""

    action: Action
    entities: dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0
    """1.0 for deterministic and UI-issued intents; the model's self-reported
    score otherwise. The validator applies a floor to model-sourced intents."""

    source: CommandSource = CommandSource.DETERMINISTIC
    raw_input: str = ""
    normalized: str = ""
    input_mode: InputMode = InputMode.TEXT

    def entity(self, name: str, default: Any = None) -> Any:
        value = self.entities.get(name, default)
        if isinstance(value, str):
            value = value.strip()
            return value if value else default
        return value

    def has(self, name: str) -> bool:
        return self.entity(name) not in (None, "")

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.action.value,
            "entities": self.entities,
            "confidence": self.confidence,
            "source": self.source.value,
        }

    # --- construction --------------------------------------------------------

    @classmethod
    def from_model_payload(
        cls, payload: dict[str, Any], *, raw_input: str = "", normalized: str = ""
    ) -> Intent:
        """Build an intent from the model's JSON.

        Deliberately forgiving about *shape* and strict about *meaning*: a
        malformed action becomes `UNKNOWN` (which the validator rejects) rather
        than raising, so one bad generation degrades to "I didn't understand"
        instead of an error dialog.
        """
        entities = payload.get("entities")
        if not isinstance(entities, dict):
            entities = {}

        try:
            confidence = float(payload.get("confidence", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0

        return cls(
            action=parse_action(payload.get("intent", "")),
            entities={str(k): v for k, v in entities.items()},
            confidence=max(0.0, min(1.0, confidence)),
            source=CommandSource.MODEL,
            raw_input=raw_input,
            normalized=normalized,
        )

    @classmethod
    def from_json(cls, text: str, *, raw_input: str = "") -> Intent:
        """Parse model output that should be a JSON object."""
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return cls(action=Action.UNKNOWN, source=CommandSource.MODEL, raw_input=raw_input)
        if not isinstance(payload, dict):
            return cls(action=Action.UNKNOWN, source=CommandSource.MODEL, raw_input=raw_input)
        return cls.from_model_payload(payload, raw_input=raw_input)

    @classmethod
    def from_ui(cls, action: Action, **entities: Any) -> Intent:
        """An intent issued by a UI affordance — no interpretation involved."""
        return cls(
            action=action,
            entities=entities,
            confidence=1.0,
            source=CommandSource.UI,
            input_mode=InputMode.UI,
        )


@dataclass(slots=True)
class ValidatedIntent:
    """An intent the validator has approved.

    A distinct type, not a flag: handlers accept only this, so it is impossible
    to dispatch something that skipped validation. The entities here are
    normalised and pruned to the action's declared set.
    """

    action: Action
    entities: dict[str, Any]
    source: CommandSource
    raw_input: str = ""
    normalized: str = ""
    input_mode: InputMode = InputMode.TEXT

    requires_confirmation: bool = False
    """Set from the action's spec. Destructive actions cannot run until the UI
    supplies a confirmation."""

    confirmed: bool = False
    """Carried outside `entities` on purpose. Confirmation is a property of the
    user's interaction, not of the interpreted request, so no interpretation
    source — model included — can set it."""

    def entity(self, name: str, default: Any = None) -> Any:
        return self.entities.get(name, default)

    def require(self, name: str) -> Any:
        """Fetch an entity the spec guarantees is present."""
        if name not in self.entities:
            raise KeyError(f"{self.action.value} handler expected entity '{name}'")
        return self.entities[name]
