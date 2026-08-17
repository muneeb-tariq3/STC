"""Setting entity — a single typed user preference."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from enum import Enum
from typing import Any


class SettingType(str, Enum):
    STRING = "string"
    INT = "int"
    FLOAT = "float"
    BOOL = "bool"
    JSON = "json"


@dataclass(slots=True)
class Setting:
    key: str
    value: Any
    value_type: SettingType = SettingType.STRING
    updated_at: str = ""

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> Setting:
        value_type = SettingType(row["value_type"])
        return cls(
            key=row["key"],
            value=decode(row["value"], value_type),
            value_type=value_type,
            updated_at=row["updated_at"],
        )

    def to_dict(self) -> dict[str, Any]:
        return {"key": self.key, "value": self.value, "type": self.value_type.value}


def infer_type(value: Any) -> SettingType:
    if isinstance(value, bool):
        return SettingType.BOOL
    if isinstance(value, int):
        return SettingType.INT
    if isinstance(value, float):
        return SettingType.FLOAT
    if isinstance(value, (dict, list)):
        return SettingType.JSON
    return SettingType.STRING


def encode(value: Any, value_type: SettingType) -> str:
    """Serialise a Python value for the TEXT column."""
    if value_type is SettingType.JSON:
        return json.dumps(value)
    if value_type is SettingType.BOOL:
        return "1" if value else "0"
    return str(value)


def decode(raw: str, value_type: SettingType) -> Any:
    """Parse a stored value back into Python, falling back to the raw text."""
    try:
        if value_type is SettingType.INT:
            return int(raw)
        if value_type is SettingType.FLOAT:
            return float(raw)
        if value_type is SettingType.BOOL:
            return raw in ("1", "true", "True")
        if value_type is SettingType.JSON:
            return json.loads(raw)
    except (ValueError, json.JSONDecodeError):
        return raw
    return raw
