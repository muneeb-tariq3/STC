"""Facts about the user's own data, for grounded answers.

"What should I work on next?" is a question about the database, not a question
for a language model. This service answers the database part — deterministically,
through the existing services, with no SQL of its own — and hands the model a
short factual brief when a model is involved at all.

Three rules:

* **No invention.** Every figure the Chatbot states about the user's work comes
  from here. If this returns nothing, the honest answer is "you have nothing
  recorded", not a plausible-sounding list.
* **No database internals reach the model.** The model sees "3 tasks overdue,
  the oldest is 'Renew insurance'", never a row, an id, or a column name. A
  brief is prose-shaped facts, so a small model cannot leak a schema it was
  never shown.
* **Simple retrieval never wakes a model at all.** "Show today's tasks" is a
  query with an exact answer; `answer_directly` returns it and the chat path
  stops there. Spending fifteen seconds of inference to list five rows would
  be absurd.

The budget is deliberate: `MAX_BRIEF_ITEMS` items and nothing else. A brief
that grew with the user's workload would push the conversation out of a
2048-token window exactly when the user had most to talk about.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from stc.core.logging_setup import get_logger
from stc.models.task import TaskStatus
from stc.services.project_service import ProjectService
from stc.services.schedule_service import ScheduleService
from stc.services.search_service import SearchService
from stc.services.task_service import TaskService

_log = get_logger("services.retrieval")

MAX_BRIEF_ITEMS = 6
"""Items of each kind in a model brief. Six is what fits comfortably beside a
conversation in a 2048-token window."""


@dataclass(slots=True)
class Brief:
    """A compact, factual snapshot. Prose in, prose out — no records."""

    lines: list[str] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return not self.lines

    def render(self) -> str:
        return "\n".join(self.lines)


class RetrievalService:
    """Reads the user's data so the Chatbot does not have to guess at it."""

    def __init__(
        self,
        tasks: TaskService,
        projects: ProjectService,
        schedule: ScheduleService,
        search: SearchService,
    ) -> None:
        self._tasks = tasks
        self._projects = projects
        self._schedule = schedule
        self._search = search

    # --- direct answers ------------------------------------------------------

    def answer_directly(self, topic: str) -> str:
        """A complete answer to a simple factual question, or "".

        Checked before any model call. The topics here are the ones with an
        exact answer that no amount of language modelling would improve.
        """
        handler = {
            "today": self._today,
            "overdue": self._overdue,
            "upcoming": self._upcoming,
            "tasks": self._pending,
            "projects": self._active_projects,
            "next": self._next_up,
            "summary": self._summary,
        }.get(topic)
        if handler is None:
            return ""
        try:
            return handler()
        except Exception:
            _log.exception("Retrieval for %r failed", topic)
            return ""

    def _today(self) -> str:
        tasks = self._tasks.today()
        events = self._schedule.day(date.today())
        if not tasks and not events:
            return "Nothing is scheduled for today."
        parts = []
        if tasks:
            parts.append(
                f"{len(tasks)} task{'s' if len(tasks) != 1 else ''} due today: "
                + ", ".join(task.title for task in tasks[:MAX_BRIEF_ITEMS])
            )
        if events:
            parts.append(
                f"{len(events)} event{'s' if len(events) != 1 else ''}: "
                + ", ".join(event.title for event in events[:MAX_BRIEF_ITEMS])
            )
        return ". ".join(parts) + "."

    def _overdue(self) -> str:
        overdue = self._overdue_tasks()
        if not overdue:
            return "Nothing is overdue."
        titles = ", ".join(task.title for task in overdue[:MAX_BRIEF_ITEMS])
        return (
            f"{len(overdue)} task{'s are' if len(overdue) != 1 else ' is'} "
            f"overdue: {titles}."
        )

    def _upcoming(self) -> str:
        tasks = self._tasks.upcoming(days=7)
        if not tasks:
            return "Nothing is due in the next week."
        titles = ", ".join(task.title for task in tasks[:MAX_BRIEF_ITEMS])
        return f"{len(tasks)} due in the next week: {titles}."

    def _pending(self) -> str:
        pending = self._pending_tasks()
        if not pending:
            return "You have no open tasks."
        titles = ", ".join(task.title for task in pending[:MAX_BRIEF_ITEMS])
        more = len(pending) - MAX_BRIEF_ITEMS
        suffix = f", and {more} more" if more > 0 else ""
        return f"{len(pending)} open: {titles}{suffix}."

    def _active_projects(self) -> str:
        projects = self._projects.list()
        if not projects:
            return "You have no projects yet."
        names = ", ".join(
            f"{project.name} ({project.progress}%)"
            for project in projects[:MAX_BRIEF_ITEMS]
        )
        return f"{len(projects)} project{'s' if len(projects) != 1 else ''}: {names}."

    def _next_up(self) -> str:
        """What to do next — ranked deterministically, not by a model.

        Overdue first, then due today, then by priority. Stating the rule is
        the point: a recommendation the user can predict is one they can
        disagree with, and "the model thought so" is not a reason.
        """
        candidates = self._rank()
        if not candidates:
            return "Nothing is waiting — your list is clear."
        best = candidates[0]
        reason = self._reason_for(best)
        alternatives = ", ".join(task.title for task in candidates[1:3])
        tail = f" After that: {alternatives}." if alternatives else ""
        return f"Start with “{best.title}” — {reason}.{tail}"

    def _summary(self) -> str:
        task_summary = self._tasks.summary()
        project_summary = self._projects.summary()
        return (
            f"{task_summary.get('open', 0)} open tasks, "
            f"{task_summary.get('completed', 0)} completed, "
            f"{project_summary.get('active', 0)} active projects."
        )

    # --- briefs for the model ------------------------------------------------

    def brief(self, *, include_projects: bool = True) -> Brief:
        """Facts to ground a recommendation, short enough to afford."""
        result = Brief()
        try:
            overdue = self._overdue_tasks()
            pending = self._pending_tasks()
            today = self._tasks.today()

            result.facts = {
                "openTasks": len(pending),
                "overdueTasks": len(overdue),
                "dueToday": len(today),
            }
            if overdue:
                result.lines.append(
                    "Overdue: "
                    + ", ".join(task.title for task in overdue[:MAX_BRIEF_ITEMS])
                )
            if today:
                result.lines.append(
                    "Due today: "
                    + ", ".join(task.title for task in today[:MAX_BRIEF_ITEMS])
                )
            if pending and not overdue and not today:
                result.lines.append(
                    "Open tasks: "
                    + ", ".join(task.title for task in pending[:MAX_BRIEF_ITEMS])
                )
            if include_projects:
                projects = self._projects.list()
                if projects:
                    result.lines.append(
                        "Projects: "
                        + ", ".join(
                            f"{project.name} {project.progress}%"
                            for project in projects[:MAX_BRIEF_ITEMS]
                        )
                    )
                    result.facts["projects"] = len(projects)
        except Exception:
            # A brief is an enhancement. Failing to build one must not stop the
            # user getting an answer, so it degrades to no facts rather than an
            # error — and the caller can see it is empty.
            _log.exception("Could not build a data brief")
            return Brief()
        return result

    def find(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Deterministic search across the user's records.

        The Chatbot uses this for "find my presentation task" — the existing
        search service, with its existing index, not a model reading rows.
        """
        if not query.strip():
            return []
        try:
            return [result.to_dict() for result in self._search.search(query)[:limit]]
        except Exception:
            _log.exception("Search for %r failed", query)
            return []

    # --- internals -----------------------------------------------------------

    def _pending_tasks(self) -> list[Any]:
        return [
            task for task in self._tasks.list()
            if task.status is not TaskStatus.DONE
        ]

    def _overdue_tasks(self) -> list[Any]:
        today = date.today()
        result = []
        for task in self._pending_tasks():
            due = getattr(task, "due_on", None)
            if not due:
                continue
            parsed = self._as_date(due)
            if parsed is not None and parsed < today:
                result.append(task)
        return result

    def _rank(self) -> list[Any]:
        """Overdue, then due soonest, then by priority. Stated, not learned."""
        today = date.today()
        weights = {"high": 0, "normal": 1, "low": 2}

        def key(task: Any) -> tuple[int, int, int]:
            due = self._as_date(getattr(task, "due_on", None))
            if due is None:
                distance = 999
            else:
                distance = (due - today).days
            overdue = 0 if distance < 0 else 1
            priority = weights.get(self._priority_of(task), 1)
            return (overdue, distance, priority)

        return sorted(self._pending_tasks(), key=key)[:MAX_BRIEF_ITEMS]

    def _reason_for(self, task: Any) -> str:
        due = self._as_date(getattr(task, "due_on", None))
        today = date.today()
        if due is not None:
            if due < today:
                days = (today - due).days
                return f"it was due {days} day{'s' if days != 1 else ''} ago"
            if due == today:
                return "it is due today"
            if due <= today + timedelta(days=2):
                return "it is due in the next couple of days"
        if self._priority_of(task) == "high":
            return "it is marked high priority"
        return "it is the oldest thing still open"

    @staticmethod
    def _priority_of(task: Any) -> str:
        """The priority as a plain string.

        `Task.priority` is a `TaskPriority` enum, and `str()` on it yields
        "TaskPriority.HIGH" rather than "high" -- which compares equal to
        nothing and silently ranked every task as normal.
        """
        priority = getattr(task, "priority", None)
        return str(getattr(priority, "value", priority) or "normal").lower()

    @staticmethod
    def _as_date(value: Any) -> date | None:
        if value is None or value == "":
            return None
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            return None
