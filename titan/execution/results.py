"""The uniform envelope a tool returns.

Every tool run — success, refusal, failure, timeout — comes back as one of
these, so the engine and the evaluator only ever handle one shape. It mirrors
the intent of `stc.core.result.CommandResult` for the command pipeline, kept
separate because a tool result also carries a model-facing ``summary`` and a
``requires_confirmation`` flag that `CommandResult` has no concept of.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ToolResult:
    ok: bool
    summary: str = ""
    """One or two sentences the model reads on the next turn. Facts only, no
    row ids, no schema — the same discipline as `RetrievalService`'s brief."""

    data: dict[str, Any] = field(default_factory=dict)
    """Structured payload for the UI and for a follow-up tool call."""

    error: str = ""
    error_code: str = ""
    requires_confirmation: bool = False
    """The tool understood the request but needs an explicit yes (a
    destructive command). The engine surfaces this as a clarify question."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "summary": self.summary,
            "data": dict(self.data),
            "error": self.error,
            "errorCode": self.error_code,
            "requiresConfirmation": self.requires_confirmation,
        }

    # --- constructors ----------------------------------------------------

    @classmethod
    def success(cls, summary: str, **data: Any) -> ToolResult:
        return cls(ok=True, summary=summary, data=data)

    @classmethod
    def failure(cls, error: str, *, code: str = "TOOL_ERROR", **data: Any) -> ToolResult:
        return cls(ok=False, summary=error, error=error, error_code=code, data=data)

    @classmethod
    def needs_confirmation(cls, summary: str, **data: Any) -> ToolResult:
        return cls(ok=False, summary=summary, requires_confirmation=True,
                   error_code="CONFIRMATION_REQUIRED", data=data)


def normalize(value: Any) -> ToolResult:
    """Turn whatever a tool returned into a `ToolResult`.

    Tools should return a `ToolResult`; a string or dict is tolerated so a
    one-line tool stays one line.
    """
    if isinstance(value, ToolResult):
        return value
    if isinstance(value, str):
        return ToolResult(ok=True, summary=value)
    if isinstance(value, dict):
        summary = str(value.get("summary") or value.get("message") or "")
        ok = bool(value.get("ok", True))
        return ToolResult(
            ok=ok,
            summary=summary or ("done" if ok else "failed"),
            data={k: v for k, v in value.items() if k not in {"ok", "summary", "message"}},
            error="" if ok else summary,
        )
    if value is None:
        return ToolResult(ok=True, summary="done")
    return ToolResult(ok=True, summary=str(value))
