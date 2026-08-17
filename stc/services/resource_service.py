"""Resource business logic.

Resources are the user's named shortcuts — a folder, a file, a site, an app.
They are also the **allow-list** the command pipeline resolves OPEN_* targets
against, so this service is the boundary between "a name someone said" and "a
path STC will hand to Windows".
"""

from __future__ import annotations

from stc.core.errors import NotFoundError, ValidationError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory
from stc.models.resource import Resource, ResourceKind
from stc.repositories.resource_repository import ResourceRepository
from stc.services.activity_service import ActivityService

_log = get_logger("services.resource")


class ResourceService:
    def __init__(
        self, repository: ResourceRepository, events: EventBus, activity: ActivityService
    ) -> None:
        self._repo = repository
        self._events = events
        self._activity = activity

    def get(self, resource_id: int) -> Resource:
        resource = self._repo.get(resource_id)
        if resource is None:
            raise NotFoundError("That resource no longer exists.")
        return resource

    def list(
        self, kind: ResourceKind | None = None, project_id: int | None = None
    ) -> list[Resource]:
        return self._repo.list(kind=kind, project_id=project_id)

    def find(self, name: str, kind: ResourceKind | None = None) -> Resource | None:
        """Look up a registered resource by name.

        Returns ``None`` rather than raising: callers treat a miss as "not a
        known shortcut, try the next resolution strategy".
        """
        text = (name or "").strip()
        if not text:
            return None
        exact = self._repo.find_by_name(text, kind=kind)
        if exact is not None:
            return exact
        matches = [r for r in self._repo.search(text, limit=3) if kind is None or r.kind is kind]
        return matches[0] if len(matches) == 1 else None

    def search(self, fragment: str, limit: int = 20) -> list[Resource]:
        return self._repo.search(fragment, limit=limit)

    def create(
        self,
        name: str,
        kind: ResourceKind,
        target: str,
        *,
        description: str = "",
        project_id: int | None = None,
    ) -> Resource:
        clean_name = (name or "").strip()
        clean_target = (target or "").strip()
        if not clean_name:
            raise ValidationError("A resource needs a name.", field="name")
        if not clean_target:
            raise ValidationError("A resource needs a target.", field="target")

        resource_id = self._repo.create(
            {
                "name": clean_name,
                "kind": kind.value,
                "target": clean_target,
                "description": description.strip(),
                "project_id": project_id,
            }
        )
        self._events.publish(
            Event.RESOURCE_CHANGED, source="resource_service", action="created", id=resource_id
        )
        self._activity.record(
            ActivityCategory.RESOURCE, "created", f"Added resource “{clean_name}”",
            entity_type="resource", entity_id=resource_id,
        )
        return self.get(resource_id)

    def update(self, resource_id: int, changes: dict[str, object]) -> Resource:
        resource = self.get(resource_id)
        payload: dict[str, object] = {}

        if "name" in changes:
            name = str(changes["name"]).strip()
            if not name:
                raise ValidationError("A resource needs a name.", field="name")
            payload["name"] = name
        if "target" in changes:
            target = str(changes["target"]).strip()
            if not target:
                raise ValidationError("A resource needs a target.", field="target")
            payload["target"] = target
        if "kind" in changes:
            payload["kind"] = ResourceKind(changes["kind"]).value
        if "description" in changes:
            payload["description"] = str(changes["description"]).strip()
        if "pinned" in changes:
            payload["pinned"] = int(bool(changes["pinned"]))

        if not payload:
            return resource

        self._repo.update(resource_id, payload)
        self._events.publish(
            Event.RESOURCE_CHANGED, source="resource_service", action="updated", id=resource_id
        )
        self._activity.record(
            ActivityCategory.RESOURCE, "updated", f"Updated resource “{resource.name}”",
            entity_type="resource", entity_id=resource_id,
        )
        return self.get(resource_id)

    def set_pinned(self, resource_id: int, pinned: bool) -> Resource:
        return self.update(resource_id, {"pinned": pinned})

    def delete(self, resource_id: int) -> None:
        resource = self.get(resource_id)
        self._repo.delete(resource_id)
        self._events.publish(
            Event.RESOURCE_CHANGED, source="resource_service", action="deleted", id=resource_id
        )
        self._activity.record(
            ActivityCategory.RESOURCE, "deleted", f"Removed resource “{resource.name}”",
            entity_type="resource", entity_id=resource_id,
        )

    def record_use(self, resource_id: int) -> None:
        self._repo.record_use(resource_id)
