"""Project business logic."""

from __future__ import annotations

from typing import Any

from stc.core.errors import NotFoundError, ValidationError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory
from stc.models.base import now_stamp
from stc.models.project import Project, ProjectStatus
from stc.repositories.project_repository import ProjectRepository
from stc.services.activity_service import ActivityService

_log = get_logger("services.project")

MAX_NAME_LENGTH = 120


class ProjectService:
    def __init__(
        self,
        repository: ProjectRepository,
        events: EventBus,
        activity: ActivityService,
    ) -> None:
        self._repo = repository
        self._events = events
        self._activity = activity

    # --- reads ---------------------------------------------------------------

    def get(self, project_id: int) -> Project:
        project = self._repo.get(project_id)
        if project is None:
            raise NotFoundError("That project no longer exists.")
        return project

    def list(self, status: ProjectStatus | None = None) -> list[Project]:
        return self._repo.list(status=status)

    def resolve(self, reference: int | str) -> Project:
        """Find a project by id or by name.

        Used by the command pipeline, where "in the migration project" arrives
        as text. An ambiguous name is an error, not a coin flip — acting on the
        wrong project is worse than asking.
        """
        if isinstance(reference, int):
            return self.get(reference)

        name = str(reference).strip()
        exact = self._repo.find_by_name(name)
        if exact is not None:
            return exact

        matches = self._repo.search_by_name(name, limit=5)
        if not matches:
            raise NotFoundError(f"I couldn't find a project called “{name}”.")
        if len(matches) > 1:
            options = ", ".join(p.name for p in matches[:3])
            raise ValidationError(
                f"Several projects match “{name}”: {options}. Which one?"
            )
        return matches[0]

    # --- writes --------------------------------------------------------------

    def create(
        self,
        name: str,
        *,
        description: str = "",
        status: ProjectStatus = ProjectStatus.ACTIVE,
        due_on: str | None = None,
        color: str = "",
        icon: str = "",
    ) -> Project:
        clean = self._validate_name(name)
        if self._repo.find_by_name(clean) is not None:
            raise ValidationError(f"A project called “{clean}” already exists.")

        project_id = self._repo.create(
            {
                "name": clean,
                "description": description.strip(),
                "status": status.value,
                "due_on": due_on,
                "color": color,
                "icon": icon,
            }
        )
        project = self.get(project_id)

        self._events.publish(
            Event.PROJECT_CHANGED, source="project_service", action="created", id=project_id
        )
        self._activity.record(
            ActivityCategory.PROJECT, "created", f"Created project “{clean}”",
            entity_type="project", entity_id=project_id,
        )
        return project

    def update(self, project_id: int, changes: dict[str, Any]) -> Project:
        project = self.get(project_id)
        payload: dict[str, Any] = {}

        if "name" in changes:
            clean = self._validate_name(changes["name"])
            existing = self._repo.find_by_name(clean)
            if existing is not None and existing.id != project_id:
                raise ValidationError(f"A project called “{clean}” already exists.")
            payload["name"] = clean

        for field in ("description", "color", "icon", "due_on", "starts_on"):
            if field in changes:
                payload[field] = changes[field]

        if "status" in changes:
            status = ProjectStatus(changes["status"])
            payload["status"] = status.value
            payload["archived_at"] = now_stamp() if status is ProjectStatus.ARCHIVED else None

        if not payload:
            return project

        self._repo.update(project_id, payload)
        self._events.publish(
            Event.PROJECT_CHANGED, source="project_service", action="updated", id=project_id
        )
        self._activity.record(
            ActivityCategory.PROJECT, "updated", f"Updated project “{project.name}”",
            entity_type="project", entity_id=project_id,
            metadata={"fields": sorted(payload)},
        )
        return self.get(project_id)

    def archive(self, project_id: int) -> Project:
        """Preferred alternative to deletion — reversible, keeps history."""
        return self.update(project_id, {"status": ProjectStatus.ARCHIVED.value})

    def delete(self, project_id: int) -> None:
        """Permanently remove a project.

        Tasks survive with `project_id` set to NULL (see the schema's ON DELETE
        SET NULL): losing a project must not silently destroy the work logged
        against it.
        """
        project = self.get(project_id)
        self._repo.delete(project_id)

        self._events.publish(
            Event.PROJECT_CHANGED, source="project_service", action="deleted", id=project_id
        )
        self._activity.record(
            ActivityCategory.PROJECT, "deleted", f"Deleted project “{project.name}”",
            entity_type="project", entity_id=project_id,
        )

    def refresh_progress(self, project_id: int) -> int:
        progress = self._repo.recompute_progress(project_id)
        self._events.publish(
            Event.PROJECT_CHANGED, source="project_service", action="progress", id=project_id
        )
        return progress

    def summary(self) -> dict[str, Any]:
        """Counts for the dashboard."""
        counts = self._repo.counts_by_status()
        return {
            "total": sum(counts.values()),
            "active": counts.get("active", 0),
            "onHold": counts.get("on_hold", 0),
            "completed": counts.get("completed", 0),
            "archived": counts.get("archived", 0),
        }

    # --- helpers -------------------------------------------------------------

    @staticmethod
    def _validate_name(name: str) -> str:
        clean = (name or "").strip()
        if not clean:
            raise ValidationError("A project needs a name.", field="name")
        if len(clean) > MAX_NAME_LENGTH:
            raise ValidationError(
                f"Project names are limited to {MAX_NAME_LENGTH} characters.", field="name"
            )
        return clean
