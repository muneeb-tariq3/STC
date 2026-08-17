"""The uniform result envelope returned by every command execution.

Services raise exceptions; the *command dispatcher* converts them into a
:class:`CommandResult`. QML only ever sees this shape, which keeps error
presentation consistent and stops raw exception text from leaking into the UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ResultStatus(str, Enum):
    OK = "ok"
    """The action completed."""

    NEEDS_INPUT = "needs_input"
    """The intent was understood but required entities are missing."""

    REJECTED = "rejected"
    """The action was refused by the validator or safety policy."""

    FAILED = "failed"
    """The action was attempted and failed."""


@dataclass(slots=True)
class CommandResult:
    """Outcome of one command pipeline run."""

    status: ResultStatus
    message: str
    """Short, natural, user-facing text. Rendered verbatim by the UI."""

    intent: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    """Structured payload for the UI (created ids, counts, navigation targets)."""

    missing: list[str] = field(default_factory=list)
    """Entity names still required when status is NEEDS_INPUT."""

    error_code: str | None = None

    @property
    def ok(self) -> bool:
        return self.status is ResultStatus.OK

    def to_dict(self) -> dict[str, Any]:
        """Plain dict for the QML boundary — QML never sees Python objects."""
        return {
            "status": self.status.value,
            "message": self.message,
            "intent": self.intent,
            "data": self.data,
            "missing": self.missing,
            "errorCode": self.error_code,
            "ok": self.ok,
        }

    # --- constructors --------------------------------------------------------

    @classmethod
    def success(
        cls, message: str, *, intent: str | None = None, **data: Any
    ) -> CommandResult:
        return cls(ResultStatus.OK, message, intent=intent, data=data)

    @classmethod
    def needs_input(
        cls, message: str, missing: list[str], *, intent: str | None = None
    ) -> CommandResult:
        return cls(
            ResultStatus.NEEDS_INPUT, message, intent=intent, missing=missing,
            error_code="MISSING_ENTITY",
        )

    @classmethod
    def rejected(
        cls, message: str, *, intent: str | None = None, code: str = "UNSAFE_COMMAND"
    ) -> CommandResult:
        return cls(ResultStatus.REJECTED, message, intent=intent, error_code=code)

    @classmethod
    def failed(
        cls, message: str, *, intent: str | None = None, code: str = "STC_ERROR"
    ) -> CommandResult:
        return cls(ResultStatus.FAILED, message, intent=intent, error_code=code)
