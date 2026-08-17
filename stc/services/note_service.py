"""Note business logic."""

from __future__ import annotations

from stc.core.errors import NotFoundError, ValidationError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory
from stc.models.note import Note
from stc.repositories.note_repository import NoteRepository
from stc.services.activity_service import ActivityService

_log = get_logger("services.note")

MAX_BODY_LENGTH = 20_000


class NoteService:
    def __init__(
        self, repository: NoteRepository, events: EventBus, activity: ActivityService
    ) -> None:
        self._repo = repository
        self._events = events
        self._activity = activity

    def get(self, note_id: int) -> Note:
        note = self._repo.get(note_id)
        if note is None:
            raise NotFoundError("That note no longer exists.")
        return note

    def list(self, project_id: int | None = None, task_id: int | None = None) -> list[Note]:
        return self._repo.list(project_id=project_id, task_id=task_id)

    def create(
        self,
        body: str,
        *,
        title: str = "",
        project_id: int | None = None,
        task_id: int | None = None,
    ) -> Note:
        clean = (body or "").strip()
        if not clean:
            raise ValidationError("A note needs some text.", field="body")
        if len(clean) > MAX_BODY_LENGTH:
            raise ValidationError("That note is too long to save.", field="body")

        # An untitled note takes its first line as a heading, so the notes list
        # is scannable without forcing the user to name every capture.
        heading = title.strip() or clean.splitlines()[0][:80]

        note_id = self._repo.create(
            {"title": heading, "body": clean, "project_id": project_id, "task_id": task_id}
        )
        self._events.publish(
            Event.NOTE_CHANGED, source="note_service", action="created", id=note_id
        )
        self._activity.record(
            ActivityCategory.NOTE, "created", f"Added note “{heading}”",
            entity_type="note", entity_id=note_id,
        )
        return self.get(note_id)

    def update(self, note_id: int, *, title: str | None = None, body: str | None = None,
               pinned: bool | None = None) -> Note:
        self.get(note_id)
        payload: dict[str, object] = {}
        if title is not None:
            payload["title"] = title.strip()
        if body is not None:
            payload["body"] = body.strip()
        if pinned is not None:
            payload["pinned"] = int(pinned)
        if payload:
            self._repo.update(note_id, payload)
            self._events.publish(
                Event.NOTE_CHANGED, source="note_service", action="updated", id=note_id
            )
        return self.get(note_id)

    def delete(self, note_id: int) -> None:
        note = self.get(note_id)
        self._repo.delete(note_id)
        self._events.publish(
            Event.NOTE_CHANGED, source="note_service", action="deleted", id=note_id
        )
        self._activity.record(
            ActivityCategory.NOTE, "deleted", f"Deleted note “{note.title}”",
            entity_type="note", entity_id=note_id,
        )
