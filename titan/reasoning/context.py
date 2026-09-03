"""The working memory of one reasoning turn.

Bounded and structured. It holds the user's prompt, the revised requirements,
the plan, the tool observations so far, a short slice of prior conversation,
and the current state. It does **not** hold raw model deliberation — only the
summaries the loop chose to keep.

`render_for_model` is the compact projection handed to the model on each step.
It is written to stay small: on the baseline machine the conversational window
is 2048 tokens and every token is paid on every call.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from titan.reasoning.schemas import (
    EngineState,
    Plan,
    RequirementRevision,
    ToolObservation,
)

MAX_OBSERVATIONS_IN_PROMPT = 4
MAX_CONVERSATION_TURNS = 3
MAX_SUMMARY_CHARS = 320


@dataclass(slots=True)
class TitanContext:
    prompt: str
    conversation: list[tuple[str, str]] = field(default_factory=list)
    revision: RequirementRevision | None = None
    plan: Plan = field(default_factory=Plan)
    observations: list[ToolObservation] = field(default_factory=list)
    state: EngineState = EngineState.IDLE
    iteration: int = 0

    # --- mutation ------------------------------------------------------

    def add_observation(self, observation: ToolObservation) -> None:
        self.observations.append(observation)

    @property
    def last_observation(self) -> ToolObservation | None:
        return self.observations[-1] if self.observations else None

    @property
    def success_criteria(self) -> list[str]:
        return list(self.revision.success_criteria) if self.revision else []

    # --- projection for the model -----------------------------------

    def render_for_model(self) -> str:
        """A compact briefing: goal, plan, what has been tried, what came back."""
        lines: list[str] = []
        if self.revision and self.revision.goal:
            lines.append(f"Goal: {self.revision.goal}")
        if self.revision and self.revision.constraints:
            lines.append("Constraints: " + "; ".join(self.revision.constraints[:3]))
        if self.revision and self.revision.success_criteria:
            lines.append(
                "Success when: " + "; ".join(self.revision.success_criteria[:3])
            )
        if not self.plan.empty:
            steps = ", ".join(
                f"{step.step}.{step.tool}" for step in self.plan.steps[:6]
            )
            lines.append(f"Plan: {steps}")

        recent = self.observations[-MAX_OBSERVATIONS_IN_PROMPT:]
        if recent:
            lines.append("Results so far:")
            for index, obs in enumerate(recent, start=1):
                status = "ok" if obs.ok else f"failed ({obs.error_code or 'error'})"
                summary = _clip(obs.summary, MAX_SUMMARY_CHARS)
                lines.append(f"  {index}. {obs.tool} -> {status}: {summary}")
        else:
            lines.append("No tools run yet.")
        return "\n".join(lines)

    def transcript_tail(self) -> str:
        """The last few exchanges, oldest first — for the revision prompt so a
        follow-up ('what about next week?') has something to resolve against."""
        if not self.conversation:
            return ""
        tail = self.conversation[-MAX_CONVERSATION_TURNS:]
        return "\n".join(
            f"User: {_clip(u, 200)}\nTitan: {_clip(a, 200)}" for u, a in tail
        )

    def tools_used(self) -> list[str]:
        return [obs.tool for obs in self.observations]


def _clip(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
