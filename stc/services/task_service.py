"""Task business logic."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from stc.core.errors import NotFoundError, ValidationError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory
from stc.models.base import now_stamp
from stc.models.task import Task, TaskPriority, TaskStatus
from stc.repositories.task_repository import TaskRepository
from stc.services.activity_service import ActivityService
from stc.services.project_service import ProjectService

_log = get_logger("services.task")

MAX_TITLE_LENGTH = 200


class TaskService:
    def __init__(
        self,
        repository: TaskRepository,
        projects: ProjectService,
        events: EventBus,
        activity: ActivityService,
    ) -> None:
        self._repo = repository
        self._projects = projects
        self._events = events
        self._activity = activity

    # --- reads ---------------------------------------------------------------

    def get(self, task_id: int) -> Task:
        task = self._repo.get(task_id)
        if task is None:
            raise NotFoundError("That task no longer exists.")
        return task

    def list(
        self,
        *,
        project_id: int | None = None,
        status: TaskStatus | None = None,
        due_before: str | None = None,
        include_closed: bool = False,
        limit: int = 200,
    ) -> list[Task]:
        return self._repo.list(
            project_id=project_id, status=status, due_before=due_before,
            include_closed=include_closed, limit=limit,
        )

    def today(self) -> list[Task]:
        """Open tasks due today or already overdue."""
        return self._repo.list(due_before=date.today().isoformat(), include_closed=False)

    def upcoming(self, days: int = 7) -> list[Task]:
        start = date.today().isoformat()
        end = (date.today() + timedelta(days=days)).isoformat()
        return [t for t in self._repo.due_between(start, end) if not t.status.is_closed]

    def resolve(self, reference: int | str) -> Task:
        """Find a task by id or by title text.

        Ambiguity is surfaced rather than resolved silently, for the same
        reason as projects: completing the wrong task is a real cost.
        """
        if isinstance(reference, int):
            return self.get(reference)

        text = str(reference).strip()
        matches = self._repo.search(text, limit=5)
        open_matches = [t for t in matches if not t.status.is_closed] or matches

        if not open_matches:
            raise NotFoundError(f"I couldn't find a task matching “{text}”.")
        if len(open_matches) > 1:
            exact = [t for t in open_matches if t.title.lower() == text.lower()]
            if len(exact) == 1:
                return exact[0]
            options = "; ".join(t.title for t in open_matches[:3])
            raise ValidationError(f"Several tasks match “{text}”: {options}. Which one?")
        return open_matches[0]

    # --- writes --------------------------------------------------------------

    def create(
        self,
        title: str,
        *,
        project: int | str | None = None,
        due_on: str | None = None,
        due_time: str | None = None,
        priority: TaskPriority = TaskPriority.NORMAL,
        notes: str = "",
    ) -> Task:
        clean = self._validate_title(title)

        project_id = None
        if project not in (None, ""):
            project_id = self._projects.resolve(project).id

        task_id = self._repo.create(
            {
                "project_id": project_id,
                "title": clean,
                "notes": notes.strip(),
                "status": TaskStatus.TODO.value,
                "priority": priority.value,
                "due_on": due_on,
                "due_time": due_time,
                "sort_order": self._repo.next_sort_order(project_id),
            }
        )
        task = self.get(task_id)

        if project_id is not None:
            self._projects.refresh_progress(project_id)

        self._events.publish(
            Event.TASK_CHANGED, source="task_service", action="created", id=task_id
        )
        self._activity.record(
            ActivityCategory.TASK, "created", f"Created task “{clean}”",
            entity_type="task", entity_id=task_id,
        )
        return task

    def update(self, task_id: int, changes: dict[str, Any]) -> Task:
        task = self.get(task_id)
        payload: dict[str, Any] = {}

        if "title" in changes:
            payload["title"] = self._validate_title(changes["title"])

        for field in ("notes", "due_on", "due_time", "sort_order"):
            if field in changes:
                payload[field] = changes[field]

        if "priority" in changes:
            payload["priority"] = TaskPriority(changes["priority"]).value

        if "project" in changes:
            reference = changes["project"]
            payload["project_id"] = (
                None if reference in (None, "") else self._projects.resolve(reference).id
            )

        if "status" in changes:
            status = TaskStatus(changes["status"])
            payload["status"] = status.value
            payload["completed_at"] = now_stamp() if status is TaskStatus.DONE else None

        if not payload:
            return task

        self._repo.update(task_id, payload)
        updated = self.get(task_id)

        # Progress is a cached aggregate; refresh both sides of a project move.
        for project_id in {task.project_id, updated.project_id} - {None}:
            self._projects.refresh_progress(project_id)

        self._events.publish(
            Event.TASK_CHANGED, source="task_service", action="updated", id=task_id
        )
        self._activity.record(
            ActivityCategory.TASK, "updated", f"Updated task “{updated.title}”",
            entity_type="task", entity_id=task_id, metadata={"fields": sorted(payload)},
        )
        return updated

    def complete(self, task_id: int) -> Task:
        task = self.get(task_id)
        if task.status is TaskStatus.DONE:
            return task
        updated = self.update(task_id, {"status": TaskStatus.DONE.value})
        self._activity.record(
            ActivityCategory.TASK, "completed", f"Completed “{updated.title}”",
            entity_type="task", entity_id=task_id,
        )
        return updated

    def reopen(self, task_id: int) -> Task:
        return self.update(task_id, {"status": TaskStatus.TODO.value})

    def delete(self, task_id: int) -> None:
        task = self.get(task_id)
        self._repo.delete(task_id)

        if task.project_id is not None:
            self._projects.refresh_progress(task.project_id)

        self._events.publish(
            Event.TASK_CHANGED, source="task_service", action="deleted", id=task_id
        )
        self._activity.record(
            ActivityCategory.TASK, "deleted", f"Deleted task “{task.title}”",
            entity_type="task", entity_id=task_id,
        )

    def summary(self) -> dict[str, Any]:
        """Counts for the dashboard."""
        counts = self._repo.counts_by_status()
        open_count = counts.get("todo", 0) + counts.get("in_progress", 0) + counts.get("blocked", 0)
        overdue = [
            t for t in self._repo.list(
                due_before=(date.today() - timedelta(days=1)).isoformat(),
                include_closed=False,
            )
        ]
        return {
            "total": sum(counts.values()),
            "open": open_count,
            "done": counts.get("done", 0),
            "blocked": counts.get("blocked", 0),
            "dueToday": len(self.today()),
            "overdue": len(overdue),
        }

    # --- helpers -------------------------------------------------------------

    @staticmethod
    def _validate_title(title: str) -> str:
        clean = (title or "").strip()
        if not clean:
            raise ValidationError("A task needs a title.", field="title")
        if len(clean) > MAX_TITLE_LENGTH:
            raise ValidationError(
                f"Task titles are limited to {MAX_TITLE_LENGTH} characters.", field="title"
            )
        return clean
