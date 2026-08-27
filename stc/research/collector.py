"""Collecting rows from several sources into one bounded, unique set.

Every result in a search passes through here, and the collector exists to
enforce four things no individual provider or adapter can:

* **One row per page.** The same question is on Reddit twice, once as
  `www.reddit.com/r/x/comments/...` and once with a tracking parameter; the
  same article is syndicated under three titles. Canonical URL first, then a
  near-duplicate title check within a domain.
* **A cap per domain.** Without one, a source that answers well floods the
  result set and the other four look broken. Diversity is a product decision
  here, not a scoring accident.
* **A cap overall.** The number of rows collected is the number of pages that
  might be fetched, and fetching is the expensive half of a search.
* **A record of what was dropped and why.** The counters feed the stats line
  and the lifecycle log, so "43 collected, 12 kept" is answerable rather than
  mysterious.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from stc.research.models import SearchHit
from stc.research.security import canonical_url, is_safe_url
from stc.research.textkit import collapse, content_terms, jaccard, shingles


@dataclass(slots=True)
class CollectorLimits:
    max_results: int = 24
    max_per_domain: int = 3
    max_per_source: int = 8
    title_duplicate_threshold: float = 0.85


@dataclass(slots=True)
class CollectorStats:
    offered: int = 0
    kept: int = 0
    duplicate_url: int = 0
    duplicate_title: int = 0
    domain_capped: int = 0
    source_capped: int = 0
    unsafe: int = 0
    full: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "offered": self.offered,
            "kept": self.kept,
            "duplicateUrl": self.duplicate_url,
            "duplicateTitle": self.duplicate_title,
            "domainCapped": self.domain_capped,
            "sourceCapped": self.source_capped,
            "unsafe": self.unsafe,
            "full": self.full,
        }


class ResultCollector:
    """Accumulates hits from every source, keeping the set unique and bounded."""

    def __init__(self, limits: CollectorLimits | None = None) -> None:
        self._limits = limits or CollectorLimits()
        self._hits: list[SearchHit] = []
        self._seen_urls: set[str] = set()
        self._titles: dict[str, list[tuple[str, set[str]]]] = {}
        self._per_domain: Counter[str] = Counter()
        self._per_source: Counter[str] = Counter()
        self.stats = CollectorStats()

    def __len__(self) -> int:
        return len(self._hits)

    @property
    def full(self) -> bool:
        return len(self._hits) >= self._limits.max_results

    @property
    def hits(self) -> list[SearchHit]:
        return list(self._hits)

    def domains(self) -> list[str]:
        return sorted(self._per_domain)

    def add(self, hit: SearchHit) -> bool:
        """Offer one row. Returns whether it was kept."""
        self.stats.offered += 1
        limits = self._limits

        if self.full:
            self.stats.full += 1
            return False
        if not hit.url or not is_safe_url(hit.url):
            self.stats.unsafe += 1
            return False

        key = canonical_url(hit.url)
        if key in self._seen_urls:
            self.stats.duplicate_url += 1
            return False

        domain = hit.domain or ""
        if domain and self._per_domain[domain] >= limits.max_per_domain:
            self.stats.domain_capped += 1
            return False
        if hit.source_id and self._per_source[hit.source_id] >= limits.max_per_source:
            self.stats.source_capped += 1
            return False

        # Short titles are compared exactly and long ones by overlap. Shingling
        # a three-word title reduces it to a single shingle, so "Release 1" and
        # "Release 2" came out identical -- the check was removing real results
        # rather than repeats. Six content words is where overlap starts to mean
        # something.
        title_key = collapse(hit.title).casefold()
        fingerprint = shingles(hit.title, 4)
        long_enough = len(content_terms(hit.title)) >= 6
        for seen_key, seen in self._titles.get(domain, ()):
            if seen_key == title_key:
                self.stats.duplicate_title += 1
                return False
            if long_enough and jaccard(fingerprint, seen) >= limits.title_duplicate_threshold:
                self.stats.duplicate_title += 1
                return False

        self._seen_urls.add(key)
        self._titles.setdefault(domain, []).append((title_key, fingerprint))
        self._per_domain[domain] += 1
        if hit.source_id:
            self._per_source[hit.source_id] += 1
        self._hits.append(hit)
        self.stats.kept += 1
        return True

    def add_all(self, hits: list[SearchHit]) -> int:
        return sum(1 for hit in hits if self.add(hit))

    def summary(self) -> dict[str, Any]:
        return {
            **self.stats.to_dict(),
            "domains": len(self._per_domain),
            "sources": len(self._per_source),
        }
