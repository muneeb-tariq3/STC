"""The reasoning half of Titan: analyze, revise, plan, decide, evaluate.

Pure. Standard library only, plus `titan.execution` and `titan.tools.base`.
Nothing here imports `stc` — the loop is exercised in tests with a fake model
and fake tools, and that is only possible because it reaches for nothing real.
"""

from __future__ import annotations

from titan.reasoning.context import TitanContext
from titan.reasoning.engine import DEFAULT_MAX_ITERATIONS, SmartReasoningEngine
from titan.reasoning.evaluator import Evaluator
from titan.reasoning.model import LanguageModel
from titan.reasoning.planner import Planner
from titan.reasoning.schemas import (
    EngineState,
    Evaluation,
    EvaluationStatus,
    ModelAction,
    Plan,
    PlanStep,
    RequirementRevision,
    ToolObservation,
    TurnResult,
)

__all__ = [
    "DEFAULT_MAX_ITERATIONS",
    "EngineState",
    "Evaluation",
    "EvaluationStatus",
    "Evaluator",
    "LanguageModel",
    "ModelAction",
    "Plan",
    "PlanStep",
    "Planner",
    "RequirementRevision",
    "SmartReasoningEngine",
    "TitanContext",
    "ToolObservation",
    "TurnResult",
]
