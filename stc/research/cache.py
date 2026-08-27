"""A bounded cache for search results and read pages.

Repeating a search a minute later should not open Chromium again, and the deep
sources should not be asked the same site-restricted question twice in one
session. But a cache in a local-first application is also the place where a
record of what someone searched for accumulates, so this one is written with
both facts in mind:

* **Bounded three ways** — a time-to-live, a maximum number of entries, and a
  maximum size on disk. Every write prunes; there is no path by which this
  grows without limit, which is the failure mode a naive cache always reaches
  eventually.
* **Metadata, not archives.** SERP entries keep titles, URLs and snippets.
  Page entries keep the extracted paragraphs, which is what makes the second
  search instant, and never the original HTML — storing a megabyte of markup
  to re-derive fourteen kilobytes of text is the wrong trade in both
  directions.
* **Erasable in one call.** `clear()` removes the file and the memory, because
  a user who wants their search history gone should not have to find it.

Keys are hashes of the normalized query (or of the URL), so the file does not
read as a list of what someone has been looking up.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from stc.core.logging_setup import get_logger

_log = get_logger("research.cache")

SERP_NAMESPACE = "serp"
PAGE_NAMESPACE = "page"


@dataclass(slots=True)
class CacheLimits:
    ttl_seconds: int = 1800
    """Thirty minutes. Long enough that refining a query reuses most of the
    work, short enough that "refresh" on a news-shaped query means something."""

    page_ttl_seconds: int = 3600
    max_entries: int = 240
    max_disk_bytes: int = 2 * 1024 * 1024
    persist: bool = True


@dataclass(slots=True)
class CacheStats:
    hits: int = 0
    misses: int = 0
    writes: int = 0
    evictions: int = 0
    expired: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "writes": self.writes,
            "evictions": self.evictions,
            "expired": self.expired,
        }


@dataclass(slots=True)
class _Entry:
    value: Any
    stored_at: float
    ttl: float
    used_at: float = field(default_factory=time.time)


def _key(namespace: str, *parts: str) -> str:
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:24]
    return f"{namespace}:{digest}"


class SearchCache:
    """Thread-safe, size-bounded, TTL-bounded key/value store."""

    def __init__(self, directory: Path | None = None, limits: CacheLimits | None = None) -> None:
        self._limits = limits or CacheLimits()
        self._directory = directory
        self._file = (directory / "research_cache.json") if directory else None
        self._lock = threading.RLock()
        self._entries: dict[str, _Entry] = {}
        self.stats = CacheStats()
        self._load()

    # --- public API ----------------------------------------------------------

    def serp_key(self, query: str, provider: str) -> str:
        return _key(SERP_NAMESPACE, query.strip().lower(), provider)

    def page_key(self, url: str) -> str:
        return _key(PAGE_NAMESPACE, url)

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                self.stats.misses += 1
                return None
            if time.time() - entry.stored_at > entry.ttl:
                del self._entries[key]
                self.stats.expired += 1
                self.stats.misses += 1
                return None
            entry.used_at = time.time()
            self.stats.hits += 1
            return entry.value

    def put(self, key: str, value: Any, ttl: float | None = None) -> None:
        with self._lock:
            self._entries[key] = _Entry(
                value=value,
                stored_at=time.time(),
                ttl=float(ttl if ttl is not None else self._limits.ttl_seconds),
            )
            self.stats.writes += 1
            self._prune_locked()

    def put_page(self, url: str, value: Any) -> None:
        self.put(self.page_key(url), value, ttl=self._limits.page_ttl_seconds)

    def get_page(self, url: str) -> Any | None:
        return self.get(self.page_key(url))

    def clear(self) -> None:
        """Forget everything, on disk as well as in memory."""
        with self._lock:
            self._entries.clear()
            if self._file is not None and self._file.exists():
                try:
                    self._file.unlink()
                except OSError:
                    _log.warning("Could not remove the search cache file")

    def flush(self) -> None:
        """Write the cache out. Called when a search ends, not per entry."""
        if not self._limits.persist or self._file is None:
            return
        with self._lock:
            self._prune_locked()
            payload = {
                "version": 1,
                "entries": [
                    {
                        "key": key,
                        "storedAt": entry.stored_at,
                        "ttl": entry.ttl,
                        "value": entry.value,
                    }
                    for key, entry in self._entries.items()
                ],
            }
        try:
            text = json.dumps(payload, ensure_ascii=False)
            if len(text) > self._limits.max_disk_bytes:
                # Drop the oldest half rather than writing an oversized file.
                with self._lock:
                    ordered = sorted(self._entries.items(), key=lambda item: item[1].used_at)
                    for key, _ in ordered[: len(ordered) // 2]:
                        self._entries.pop(key, None)
                        self.stats.evictions += 1
                return self.flush()
            self._file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._file.with_suffix(".tmp")
            temporary.write_text(text, encoding="utf-8")
            temporary.replace(self._file)
        except (OSError, TypeError, ValueError):
            _log.warning("Could not write the search cache", exc_info=True)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                **self.stats.to_dict(),
                "entries": len(self._entries),
                "maxEntries": self._limits.max_entries,
                "ttlSeconds": self._limits.ttl_seconds,
                "file": str(self._file) if self._file else "",
            }

    # --- internals -----------------------------------------------------------

    def _prune_locked(self) -> None:
        now = time.time()
        expired = [
            key for key, entry in self._entries.items()
            if now - entry.stored_at > entry.ttl
        ]
        for key in expired:
            del self._entries[key]
            self.stats.expired += 1

        overflow = len(self._entries) - self._limits.max_entries
        if overflow > 0:
            # Least recently used first: a query being refined is read
            # repeatedly and should outlive one from ten minutes ago.
            ordered = sorted(self._entries.items(), key=lambda item: item[1].used_at)
            for key, _ in ordered[:overflow]:
                del self._entries[key]
                self.stats.evictions += 1

    def _load(self) -> None:
        if not self._limits.persist or self._file is None or not self._file.exists():
            return
        try:
            payload = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            _log.info("Search cache could not be read; starting empty")
            return
        now = time.time()
        for record in payload.get("entries", []):
            try:
                stored_at = float(record["storedAt"])
                ttl = float(record["ttl"])
            except (KeyError, TypeError, ValueError):
                continue
            if now - stored_at > ttl:
                continue
            self._entries[str(record["key"])] = _Entry(
                value=record.get("value"), stored_at=stored_at, ttl=ttl, used_at=now
            )
        self._prune_locked()
