"""The structured shapes the reasoning loop passes around.

Everything here is a plain dataclass with a `to_dict()` for the QML boundary.
There is **no hidden chain-of-thought** stored anywhere: the model's private
deliberation is stripped (`titan.reasoning.jsonio.strip_reasoning`) before any
of these are built. What survives is a structured summary — a goal, a list of
requirements, a plan, tool observations, a state — which is auditable and safe
to show.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EngineState(str, Enum):
    """Where the reasoning loop is. Exposed to the page as a status line."""

    IDLE = "idle"
    ANALYZING = "analyzing"
    PLANNING = "planning"
    EXECUTING = "executing"
    EVALUATING = "evaluating"
    COMPLETED = "completed"
    FAILED = "failed"


class EvaluationStatus(str, Enum):
    CONTINUE = "continue"
    COMPLETE = "complete"
    FAILED = "failed"
    CLARIFY = "clarify"


class ActionKind(str, Enum):
    TOOL = "tool"
    FINISH = "finish"
    CLARIFY = "clarify"


# --- requirement revision ---------------------------------------------------


@dataclass(slots=True)
class RequirementRevision:
    """The model's reinterpretation of the request, before any tool runs.

    Produced by `Planner.revise`. The stage is strictly non-executing: it only
    turns a sentence into a structured statement of what success would look
    like.
    """

    goal: str = ""
    intent: str = ""
    requirements: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    verification_needed: bool = False
    candidate_tools: list[str] = field(default_factory=list)
    success_criteria: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "intent": self.intent,
            "requirements": list(self.requirements),
            "constraints": list(self.constraints),
            "missingInformation": list(self.missing_information),
            "verificationNeeded": self.verification_needed,
            "candidateTools": list(self.candidate_tools),
            "successCriteria": list(self.success_criteria),
        }


# --- plan ------------------------------------------------------------------


@dataclass(slots=True)
class PlanStep:
    step: int
    tool: str
    purpose: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "tool": self.tool,
            "purpose": self.purpose,
            "arguments": dict(self.arguments),
        }


@dataclass(slots=True)
class Plan:
    steps: list[PlanStep] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.steps

    def to_dict(self) -> dict[str, Any]:
        return {"plan": [step.to_dict() for step in self.steps]}


# --- one tool observation -------------------------------------------------


@dataclass(slots=True)
class ToolObservation:
    """What came back from running one tool. Compact on purpose — the summary
    is what the model reads on the next turn, and the window is small."""

    tool: str
    arguments: dict[str, Any]
    ok: bool
    summary: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    error_code: str = ""
    requires_confirmation: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "arguments": dict(self.arguments),
            "ok": self.ok,
            "summary": self.summary,
            "data": dict(self.data),
            "error": self.error,
            "errorCode": self.error_code,
            "requiresConfirmation": self.requires_confirmation,
        }


# --- one model decision --------------------------------------------------


@dataclass(slots=True)
class ModelAction:
    """A validated `{"action": ...}` object from the model.

    `titan.reasoning.protocol.parse_model_action` is the only constructor that
    should be trusted: it rejects unknown tools and malformed shapes before one
    of these exists.
    """

    kind: ActionKind
    tool: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    answer: str = ""
    question: str = ""
    malformed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.kind.value,
            "tool": self.tool,
            "arguments": dict(self.arguments),
            "answer": self.answer,
            "question": self.question,
        }


# --- one evaluation ----------------------------------------------------


@dataclass(slots=True)
class Evaluation:
    status: EvaluationStatus
    reason: str = ""
    confidence: float = 0.0
    next_tool: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    question: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "reason": self.reason,
            "confidence": round(self.confidence, 3),
            "nextTool": self.next_tool,
            "arguments": dict(self.arguments),
            "question": self.question,
        }


# --- the whole turn --------------------------------------------------


@dataclass(slots=True)
class TurnResult:
    """The outcome of one user prompt through the engine."""

    state: EngineState
    answer: str = ""
    question: str = ""
    error: str = ""
    source: str = "titan"
    iterations: int = 0
    used_model: bool = False
    revision: RequirementRevision | None = None
    plan: Plan | None = None
    observations: list[ToolObservation] = field(default_factory=list)
    confidence: float = 0.0
    requires_confirmation: bool = False
    duration_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.state is EngineState.COMPLETED and not self.error

    @property
    def needs_user(self) -> bool:
        return bool(self.question)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "answer": self.answer,
            "question": self.question,
            "error": self.error,
            "ok": self.ok,
            "needsUser": self.needs_user,
            "source": self.source,
            "iterations": self.iterations,
            "usedModel": self.used_model,
            "revision": self.revision.to_dict() if self.revision else None,
            "plan": self.plan.to_dict() if self.plan else None,
            "observations": [obs.to_dict() for obs in self.observations],
            "toolsUsed": [obs.tool for obs in self.observations],
            "confidence": round(self.confidence, 3),
            "requiresConfirmation": self.requires_confirmation,
            "durationMs": self.duration_ms,
        }
