"""Web Search and Deep Search, as the application sees them.

The engine below this knows how to search; this service owns the things that
have a lifetime — the guest browser, the cache, the limits built from
configuration, and the rule that only one search runs at a time.

That last one is a resource decision, not a convenience. One search already
opens up to three concurrent Chromium tabs; two searches would double it on a
two-core machine, and the second would be slower than if it had waited. The
bridge refuses a second submission for the same reason the Assistant refuses a
second question.

The browser is started on the first search and closed when it has been idle
for a while, when the resource manager asks for memory back, or at shutdown —
whichever comes first. A Chromium process outliving the search that needed it
is the failure this service is written to prevent, so every path that can end
a search also ends the browser.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from stc.core.config import ResearchConfig
from stc.core.logging_setup import get_logger
from stc.research.adapters import DEEP_SOURCES
from stc.research.browser import (
    BrowserOptions,
    BrowserUnavailable,
    CancelToken,
    Fetcher,
    HeadlessBrowser,
)
from stc.research.cache import CacheLimits, SearchCache
from stc.research.engine import ResearchEngine, SearchLimits
from stc.research.extraction import ExtractionLimits
from stc.research.information import InformationLimits
from stc.research.models import SearchMode, SearchOutcome, SearchProgress
from stc.research.providers import PROVIDERS, SearxProvider

_log = get_logger("services.research")

ProgressCallback = Callable[[SearchProgress], None]


class ResearchService:
    """One search at a time, one browser, one cache."""

    def __init__(
        self,
        config: ResearchConfig,
        cache_dir: Path | None = None,
        lifecycle: Any = None,
        monitor: Any = None,
        browser_factory: Callable[[BrowserOptions], Fetcher] | None = None,
    ) -> None:
        self._config = config
        self._lifecycle = lifecycle
        self._monitor = monitor
        self._browser_factory = browser_factory
        self._lock = threading.RLock()
        self._browser: Fetcher | None = None
        self._last_used = 0.0
        self._cancel = CancelToken()
        self._running = False
        self._searches = 0

        self._cache = SearchCache(
            (cache_dir / "research") if cache_dir else None,
            CacheLimits(
                ttl_seconds=config.cache_ttl_seconds,
                page_ttl_seconds=config.cache_page_ttl_seconds,
                max_entries=config.cache_max_entries,
                max_disk_bytes=config.cache_max_disk_bytes,
                persist=config.cache_persist,
            ),
        )
        # The configured SearXNG instance replaces the default in the shared
        # provider table. Done once, here, rather than threading an instance
        # URL through every call site.
        if config.searx_instance:
            PROVIDERS["searxng"] = SearxProvider(config.searx_instance)

        self._engine = ResearchEngine(
            fetcher_factory=self._fetcher,
            cache=self._cache,
            lifecycle=lifecycle,
            provider_order=self.provider_order,
            monitor=monitor,
        )

    # --- configuration -------------------------------------------------------

    @property
    def provider_order(self) -> tuple[str, ...]:
        names = [
            name.strip() for name in (self._config.provider_order or "").split(",")
            if name.strip() in PROVIDERS
        ]
        return tuple(names) or tuple(PROVIDERS)

    @property
    def enabled(self) -> bool:
        return bool(self._config.enabled)

    @property
    def busy(self) -> bool:
        with self._lock:
            return self._running

    def limits_for(self, mode: SearchMode) -> SearchLimits:
        """Build the engine's ceilings from configuration."""
        config = self._config
        if mode is SearchMode.DEEP:
            return SearchLimits(
                mode=SearchMode.DEEP,
                provider_results=max(4, config.per_source_results + 2),
                per_source_results=config.per_source_results,
                max_results=config.deep_max_results,
                max_per_domain=3,
                max_pages=config.deep_max_pages,
                page_concurrency=config.deep_page_concurrency,
                total_budget_seconds=float(config.deep_budget_seconds),
                navigation_timeout_ms=config.navigation_timeout_ms,
                idle_timeout_ms=config.idle_timeout_ms,
                max_total_extract_chars=config.deep_extract_chars * 9,
                extraction=ExtractionLimits(
                    max_html_chars=config.max_html_chars,
                    max_chars=config.deep_extract_chars,
                    max_paragraphs=140,
                ),
                information=InformationLimits(passages_per_result=3),
            )
        return SearchLimits(
            mode=SearchMode.WEB,
            provider_results=max(6, config.web_max_results),
            max_results=config.web_max_results,
            max_per_domain=2,
            # One provider is the only source in Web mode, so the per-source
            # cap must not sit below the result limit -- it exists to stop one
            # *deep* source crowding out the other four, and here it would
            # simply throw away rows that were already fetched.
            max_per_source=config.web_max_results,
            max_pages=config.web_max_pages,
            page_concurrency=config.web_page_concurrency,
            total_budget_seconds=float(config.web_budget_seconds),
            navigation_timeout_ms=config.navigation_timeout_ms,
            idle_timeout_ms=max(2000, config.idle_timeout_ms - 1000),
            max_total_extract_chars=config.web_extract_chars * 5,
            extraction=ExtractionLimits(
                max_html_chars=config.max_html_chars,
                max_chars=config.web_extract_chars,
                max_paragraphs=80,
            ),
            information=InformationLimits(passages_per_result=2),
        )

    # --- searching -----------------------------------------------------------

    def search(
        self,
        query: str,
        mode: str | SearchMode = SearchMode.WEB,
        *,
        progress: ProgressCallback | None = None,
        refresh: bool = False,
    ) -> SearchOutcome:
        """Run one search on the calling thread. Never raises."""
        chosen = SearchMode(mode)
        outcome = SearchOutcome(mode=chosen, query=query.strip())

        if not self.enabled:
            outcome.error = "Search is switched off in Settings."
            return outcome

        with self._lock:
            if self._running:
                outcome.error = "A search is already running."
                return outcome
            self._running = True
            self._cancel = CancelToken()
            self._searches += 1

        try:
            return self._engine.search(
                query,
                chosen,
                limits=self.limits_for(chosen),
                progress=progress,
                cancel=self._cancel,
                refresh=refresh,
            )
        except BrowserUnavailable as exc:
            _log.warning("Headless browser unavailable: %s", exc)
            outcome.error = (
                "The search browser is not installed. Run: "
                "pip install playwright, then python -m playwright install chromium"
            )
            return outcome
        except Exception:
            _log.exception("Search failed")
            outcome.error = "The search could not be completed."
            return outcome
        finally:
            with self._lock:
                self._running = False
                self._last_used = time.monotonic()

    def cancel(self) -> bool:
        """Ask the running search to stop. Returns whether one was running."""
        with self._lock:
            if not self._running:
                return False
            self._cancel.cancel()
        _log.info("Search cancellation requested")
        return True

    # --- browser lifetime ----------------------------------------------------

    def _fetcher(self) -> Fetcher:
        """The guest browser, started on demand and reused between searches."""
        with self._lock:
            if self._browser is not None:
                self._last_used = time.monotonic()
                return self._browser

            options = BrowserOptions(
                navigation_timeout_ms=self._config.navigation_timeout_ms,
                idle_timeout_ms=self._config.idle_timeout_ms,
                max_html_chars=self._config.max_html_chars,
                concurrency=max(
                    self._config.web_page_concurrency, self._config.deep_page_concurrency
                ),
            )
            if self._browser_factory is not None:
                browser: Fetcher = self._browser_factory(options)
            else:
                browser = HeadlessBrowser(
                    options,
                    cancel=self._cancel,
                    on_event=lambda event, fields: self._record(event, **fields),
                )
                browser.start()
            self._browser = browser
            self._last_used = time.monotonic()
            return browser

    def tick(self) -> None:
        """Close the browser once it has been idle. Called from housekeeping."""
        with self._lock:
            if self._browser is None or self._running:
                return
            idle = time.monotonic() - self._last_used
            if idle < self._config.browser_idle_seconds:
                return
        self.release(reason="idle")

    def release(self, reason: str = "memory pressure") -> bool:
        """Give the browser back. Refuses while a search is using it."""
        with self._lock:
            if self._running:
                _log.info("Browser kept: a search is in flight")
                return False
            browser, self._browser = self._browser, None
        if browser is None:
            return False
        closer = getattr(browser, "close", None)
        if callable(closer):
            try:
                closer()
            except Exception:  # pragma: no cover - defensive
                _log.exception("Closing the search browser failed")
        _log.info("Search browser released (%s)", reason)
        return True

    def shutdown(self) -> None:
        self.cancel()
        with self._lock:
            self._running = False
        self.release(reason="shutdown")
        self._cache.flush()

    # --- diagnostics ---------------------------------------------------------

    def clear_cache(self) -> None:
        self._cache.clear()

    def status(self) -> dict[str, Any]:
        """What the page shows in its diagnostics strip. No user content."""
        with self._lock:
            browser_open = self._browser is not None
        return {
            "enabled": self.enabled,
            "busy": self.busy,
            "browserInstalled": HeadlessBrowser.available(),
            "browserOpen": browser_open,
            "providers": list(self.provider_order),
            "sources": [
                {"id": adapter.id, "name": adapter.name, "kind": adapter.kind.value}
                for adapter in DEEP_SOURCES
            ],
            "searches": self._searches,
            "cache": self._cache.status(),
            "limits": {
                "webPages": self._config.web_max_pages,
                "deepPages": self._config.deep_max_pages,
                "webBudgetSeconds": self._config.web_budget_seconds,
                "deepBudgetSeconds": self._config.deep_budget_seconds,
                "concurrency": max(
                    self._config.web_page_concurrency, self._config.deep_page_concurrency
                ),
            },
        }

    def _record(self, event: str, **fields: Any) -> None:
        if self._lifecycle is None:
            return
        try:
            self._lifecycle.record(event, **fields)
        except Exception:  # pragma: no cover
            _log.debug("Lifecycle record failed", exc_info=True)
