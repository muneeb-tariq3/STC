"""Operations log business logic."""

from __future__ import annotations

from datetime import date
from typing import Any

from stc.core.errors import NotFoundError, ValidationError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory
from stc.models.operation import Operation, OperationStatus
from stc.repositories.operation_repository import OperationRepository
from stc.services.activity_service import ActivityService
from stc.services.project_service import ProjectService

_log = get_logger("services.operation")

MAX_TITLE_LENGTH = 200
MAX_AMOUNT_MINOR = 1_000_000_000_00  # a trillion major units; a sanity bound


class OperationService:
    def __init__(
        self,
        repository: OperationRepository,
        projects: ProjectService,
        events: EventBus,
        activity: ActivityService,
    ) -> None:
        self._repo = repository
        self._projects = projects
        self._events = events
        self._activity = activity

    # --- reads ---------------------------------------------------------------

    def get(self, operation_id: int) -> Operation:
        operation = self._repo.get(operation_id)
        if operation is None:
            raise NotFoundError("That entry no longer exists.")
        return operation

    def list(
        self,
        *,
        status: OperationStatus | None = None,
        category: str | None = None,
        project_id: int | None = None,
        since: str | None = None,
        limit: int = 200,
    ) -> list[Operation]:
        return self._repo.list(
            status=status, category=category, project_id=project_id,
            since=since, limit=limit,
        )

    def resolve(self, reference: int | str) -> Operation:
        if isinstance(reference, int):
            return self.get(reference)
        text = str(reference).strip()
        matches = self._repo.search(text, limit=5)
        if not matches:
            raise NotFoundError(f"I couldn't find an entry matching “{text}”.")
        if len(matches) > 1:
            exact = [o for o in matches if o.title.lower() == text.lower()]
            if len(exact) == 1:
                return exact[0]
            options = "; ".join(o.title for o in matches[:3])
            raise ValidationError(f"Several entries match “{text}”: {options}. Which one?")
        return matches[0]

    def categories(self) -> list[str]:
        return self._repo.categories()

    def summary(self, since: str | None = None) -> dict[str, Any]:
        totals = self._repo.totals(since=since)
        counts = self._repo.counts_by_status()
        return {
            **totals,
            "inflow": totals["inflowMinor"] / 100,
            "outflow": abs(totals["outflowMinor"]) / 100,
            "net": totals["netMinor"] / 100,
            "pending": counts.get("pending", 0),
            "planned": counts.get("planned", 0),
            "completed": counts.get("completed", 0),
        }

    # --- writes --------------------------------------------------------------

    def create(
        self,
        title: str,
        *,
        category: str = "",
        status: OperationStatus = OperationStatus.PENDING,
        amount: float | None = None,
        currency: str = "",
        occurred_on: str | None = None,
        notes: str = "",
        project: int | str | None = None,
    ) -> Operation:
        clean = self._validate_title(title)
        project_id = None
        if project not in (None, ""):
            project_id = self._projects.resolve(project).id

        operation_id = self._repo.create(
            {
                "title": clean,
                "category": (category or "").strip(),
                "status": status.value,
                "amount_minor": self._to_minor(amount),
                "currency": (currency or "").strip()[:8],
                # An entry with no date is today's: an undated ledger row is
                # useless, and "now" is the only defensible default here.
                "occurred_on": occurred_on or date.today().isoformat(),
                "notes": (notes or "").strip(),
                "project_id": project_id,
            }
        )
        operation = self.get(operation_id)

        self._events.publish(
            Event.OPERATION_CHANGED, source="operation_service",
            action="created", id=operation_id,
        )
        self._activity.record(
            ActivityCategory.SYSTEM, "operation_created", f"Logged “{clean}”",
            entity_type="operation", entity_id=operation_id,
        )
        return operation

    def update(self, operation_id: int, changes: dict[str, Any]) -> Operation:
        operation = self.get(operation_id)
        payload: dict[str, Any] = {}

        if "title" in changes:
            payload["title"] = self._validate_title(changes["title"])
        for field in ("category", "currency", "notes", "occurred_on"):
            if field in changes and changes[field] is not None:
                payload[field] = str(changes[field]).strip()
        if "status" in changes:
            payload["status"] = OperationStatus(changes["status"]).value
        if "amount" in changes:
            payload["amount_minor"] = self._to_minor(changes["amount"])
        if "project" in changes:
            reference = changes["project"]
            payload["project_id"] = (
                None if reference in (None, "") else self._projects.resolve(reference).id
            )

        if not payload:
            return operation

        self._repo.update(operation_id, payload)
        self._events.publish(
            Event.OPERATION_CHANGED, source="operation_service",
            action="updated", id=operation_id,
        )
        self._activity.record(
            ActivityCategory.SYSTEM, "operation_updated", f"Updated “{operation.title}”",
            entity_type="operation", entity_id=operation_id,
            metadata={"fields": sorted(payload)},
        )
        return self.get(operation_id)

    def delete(self, operation_id: int) -> None:
        operation = self.get(operation_id)
        self._repo.delete(operation_id)
        self._events.publish(
            Event.OPERATION_CHANGED, source="operation_service",
            action="deleted", id=operation_id,
        )
        self._activity.record(
            ActivityCategory.SYSTEM, "operation_deleted", f"Deleted “{operation.title}”",
            entity_type="operation", entity_id=operation_id,
        )

    # --- helpers -------------------------------------------------------------

    @staticmethod
    def _validate_title(title: str) -> str:
        clean = (title or "").strip()
        if not clean:
            raise ValidationError("An entry needs a title.", field="title")
        if len(clean) > MAX_TITLE_LENGTH:
            raise ValidationError(
                f"Titles are limited to {MAX_TITLE_LENGTH} characters.", field="title"
            )
        return clean

    @staticmethod
    def _to_minor(amount: Any) -> int | None:
        """Convert a major-unit amount to signed minor units.

        Rounded rather than truncated, and bounded — a typo of fifteen digits
        should be refused, not stored.
        """
        if amount is None or amount == "":
            return None
        try:
            value = float(amount)
        except (TypeError, ValueError) as exc:
            raise ValidationError("That amount isn't a number.", field="amount") from exc
        minor = int(round(value * 100))
        if abs(minor) > MAX_AMOUNT_MINOR:
            raise ValidationError("That amount is too large.", field="amount")
        return minor
