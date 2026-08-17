"""Activity log persistence (append-only)."""

from __future__ import annotations

import json
from typing import Any

from stc.models.activity import ActivityCategory, ActivityEntry
from stc.models.base import now_stamp
from stc.repositories.base import BaseRepository


class ActivityRepository(BaseRepository):
    table = "activity"
    columns = (
        "occurred_at", "category", "action", "summary",
        "entity_type", "entity_id", "metadata",
    )

    def record(
        self,
        category: ActivityCategory,
        action: str,
        summary: str,
        *,
        entity_type: str = "",
        entity_id: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> int:
        return self._insert(
            {
                "occurred_at": now_stamp(),
                "category": category.value,
                "action": action,
                "summary": summary,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "metadata": json.dumps(metadata or {}),
            }
        )

    def recent(
        self, limit: int = 50, category: ActivityCategory | None = None
    ) -> list[ActivityEntry]:
        if category is not None:
            rows = self._fetch_all(
                "SELECT * FROM activity WHERE category = ? "
                "ORDER BY occurred_at DESC, id DESC LIMIT ?",
                (category.value, limit),
            )
        else:
            rows = self._fetch_all(
                "SELECT * FROM activity ORDER BY occurred_at DESC, id DESC LIMIT ?",
                (limit,),
            )
        return [ActivityEntry.from_row(row) for row in rows]

    def prune_before(self, cutoff: str) -> int:
        """Delete entries older than `cutoff`. Returns rows removed.

        Activity is the only unbounded table, so retention is enforced rather
        than left to grow across years of daily use.
        """
        with self._db.transaction() as conn:
            cursor = conn.execute("DELETE FROM activity WHERE occurred_at < ?", (cutoff,))
            return cursor.rowcount
