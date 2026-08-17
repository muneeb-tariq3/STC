"""Shared helpers for domain entities."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, time
from typing import Any

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M"


def now_stamp() -> str:
    """Current local time in the storage format."""
    return datetime.now().strftime(TIMESTAMP_FORMAT)


def parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, TIMESTAMP_FORMAT)
    except ValueError:
        # Tolerate ISO variants written by imports or older versions.
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, DATE_FORMAT).date()
    except ValueError:
        return None


def parse_time(value: str | None) -> time | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, TIME_FORMAT).time()
    except ValueError:
        return None


def format_date(value: date | None) -> str | None:
    return value.strftime(DATE_FORMAT) if value else None


def row_get(row: sqlite3.Row, key: str, default: Any = None) -> Any:
    """Read a column that may not exist in older rows."""
    try:
        return row[key]
    except (IndexError, KeyError):
        return default


def as_bool(value: Any) -> bool:
    """SQLite stores booleans as 0/1 integers."""
    return bool(value)
