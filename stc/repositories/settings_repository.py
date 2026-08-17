"""Settings persistence (key/value, typed)."""

from __future__ import annotations

from typing import Any

from stc.models.base import now_stamp
from stc.models.setting import Setting, SettingType, encode, infer_type
from stc.repositories.base import BaseRepository


class SettingsRepository(BaseRepository):
    table = "settings"
    columns = ("key", "value", "value_type", "updated_at")

    def get(self, key: str, default: Any = None) -> Any:
        row = self._fetch_one("SELECT * FROM settings WHERE key = ?", (key,))
        return Setting.from_row(row).value if row else default

    def get_setting(self, key: str) -> Setting | None:
        row = self._fetch_one("SELECT * FROM settings WHERE key = ?", (key,))
        return Setting.from_row(row) if row else None

    def all(self) -> dict[str, Any]:
        rows = self._fetch_all("SELECT * FROM settings ORDER BY key")
        return {row["key"]: Setting.from_row(row).value for row in rows}

    def set(self, key: str, value: Any, value_type: SettingType | None = None) -> None:
        resolved = value_type or infer_type(value)
        self._execute(
            """
            INSERT INTO settings (key, value, value_type, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (key) DO UPDATE SET
                value = excluded.value,
                value_type = excluded.value_type,
                updated_at = excluded.updated_at
            """,
            (key, encode(value, resolved), resolved.value, now_stamp()),
        )

    def set_many(self, values: dict[str, Any]) -> None:
        rows = []
        stamp = now_stamp()
        for key, value in values.items():
            resolved = infer_type(value)
            rows.append((key, encode(value, resolved), resolved.value, stamp))
        self._execute_many(
            """
            INSERT INTO settings (key, value, value_type, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (key) DO UPDATE SET
                value = excluded.value,
                value_type = excluded.value_type,
                updated_at = excluded.updated_at
            """,
            rows,
        )

    def remove(self, key: str) -> None:
        self._execute("DELETE FROM settings WHERE key = ?", (key,))
