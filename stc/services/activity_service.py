"""Activity feed — the record of what STC did, and why the user can trust it.

Every state-changing service calls :meth:`ActivityService.record`. That single
convention is what makes the Activity page complete rather than a subset of
whatever someone remembered to log.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.models.activity import ActivityCategory, ActivityEntry
from stc.models.base import TIMESTAMP_FORMAT
from stc.repositories.activity_repository import ActivityRepository

_log = get_logger("services.activity")

DEFAULT_RETENTION_DAYS = 180


class ActivityService:
    def __init__(self, repository: ActivityRepository, events: EventBus) -> None:
        self._repo = repository
        self._events = events

    def record(
        self,
        category: ActivityCategory,
        action: str,
        summary: str,
        *,
        entity_type: str = "",
        entity_id: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Append an entry.

        Never raises into the caller: an activity write failing must not roll
        back the real work that just succeeded.
        """
        try:
            self._repo.record(
                category, action, summary,
                entity_type=entity_type, entity_id=entity_id, metadata=metadata,
            )
        except Exception:
            _log.exception("Could not record activity: %s/%s", category.value, action)
            return

        self._events.publish(
            Event.ACTIVITY_RECORDED,
            source="activity_service",
            category=category.value,
            summary=summary,
        )

    def recent(
        self, limit: int = 50, category: ActivityCategory | None = None
    ) -> list[ActivityEntry]:
        return self._repo.recent(limit=limit, category=category)

    def prune(self, retention_days: int = DEFAULT_RETENTION_DAYS) -> int:
        """Drop entries past the retention window. Run at startup."""
        cutoff = (datetime.now() - timedelta(days=retention_days)).strftime(TIMESTAMP_FORMAT)
        removed = self._repo.prune_before(cutoff)
        if removed:
            _log.info("Pruned %d activity entries older than %d days", removed, retention_days)
        return removed
