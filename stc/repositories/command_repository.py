"""Command history persistence."""

from __future__ import annotations

import json
from typing import Any

from stc.models.base import now_stamp
from stc.models.command import CommandHistoryEntry, CommandSource, InputMode
from stc.repositories.base import BaseRepository


class CommandHistoryRepository(BaseRepository):
    table = "command_history"
    columns = (
        "occurred_at", "raw_input", "normalized", "input_mode", "intent",
        "entities", "source", "status", "error_code", "duration_ms",
    )

    def record(
        self,
        *,
        raw_input: str,
        normalized: str,
        input_mode: InputMode,
        intent: str,
        entities: dict[str, Any],
        source: CommandSource,
        status: str,
        error_code: str = "",
        duration_ms: int = 0,
    ) -> int:
        return self._insert(
            {
                "occurred_at": now_stamp(),
                "raw_input": raw_input,
                "normalized": normalized,
                "input_mode": input_mode.value,
                "intent": intent,
                "entities": json.dumps(entities),
                "source": source.value,
                "status": status,
                "error_code": error_code,
                "duration_ms": duration_ms,
            }
        )

    def recent(self, limit: int = 50) -> list[CommandHistoryEntry]:
        rows = self._fetch_all(
            "SELECT * FROM command_history ORDER BY occurred_at DESC, id DESC LIMIT ?",
            (limit,),
        )
        return [CommandHistoryEntry.from_row(row) for row in rows]

    def recent_successful_inputs(self, limit: int = 20) -> list[str]:
        """Distinct phrasings that worked — offered as command suggestions."""
        rows = self._fetch_all(
            "SELECT DISTINCT raw_input FROM command_history "
            "WHERE status = 'ok' AND raw_input != '' "
            "ORDER BY occurred_at DESC LIMIT ?",
            (limit,),
        )
        return [row["raw_input"] for row in rows]

    def accuracy_by_source(self) -> dict[str, dict[str, int]]:
        """Success/failure tallies per resolution source.

        This is how the deterministic-first policy is verified in practice: if
        the model source grows relative to deterministic, resolver patterns are
        missing.
        """
        rows = self._fetch_all(
            "SELECT source, status, COUNT(*) AS n FROM command_history "
            "GROUP BY source, status"
        )
        result: dict[str, dict[str, int]] = {}
        for row in rows:
            result.setdefault(row["source"], {})[row["status"]] = int(row["n"])
        return result

    def prune_before(self, cutoff: str) -> int:
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM command_history WHERE occurred_at < ?", (cutoff,)
            )
            return cursor.rowcount
