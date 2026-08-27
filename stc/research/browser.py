"""The headless guest browser.

One implementation, Chromium through Playwright, and it is never visible. The
contract it exists to keep is a privacy contract rather than a technical one:

* **Guest, always.** A fresh incognito context per session, no user profile, no
  extensions, no stored cookies, no `storage_state`, no downloads. The user's
  own browser — with their logins in it — is touched by exactly one thing in
  STC, and that is the `OPEN_URL` command behind the *Open Source* button.
* **Bounded.** Concurrent pages, per-page timeout, total bytes kept per page
  and the number of pages a search may open are all limits passed in, not
  defaults discovered at run time. On the baseline machine (two cores, 12 GB)
  three concurrent Chromium tabs is the point where a page fetch starts
  costing more than it returns.
* **Cheap.** Images, fonts, media and stylesheets are refused at the network
  layer. A search reads text; downloading a page's hero image to throw it away
  is pure cost, and blocking them roughly halves both the time and the memory
  of a fetch.
* **Closed.** `close()` is idempotent, joins its thread, and is called from the
  service's idle timer, from the resource manager's release hooks and from
  shutdown. A browser process outliving the search that started it is the one
  failure mode this module is written to prevent.

Playwright's sync API cannot be driven from more than one thread and cannot
overlap two navigations, so this owns a private event-loop thread and exposes
ordinary blocking methods over it. Callers stay synchronous — the search job
already runs on a worker — and still get real concurrency between pages.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from stc.core.logging_setup import get_logger
from stc.research.security import is_safe_url

_log = get_logger("research.browser")

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

BLOCKED_RESOURCE_TYPES = frozenset({"image", "media", "font", "stylesheet"})

_CHALLENGE_MARKERS = (
    "human verification", "unusual traffic", "are you a robot",
    "enable javascript and cookies", "verifying you are human",
    "access denied", "request blocked", "captcha-delivery",
)
"""Text that means the page returned 200 and still said no. Detected here so
that a challenge page is never mistaken for content — an extractor happily
turns one into a plausible-looking, entirely worthless result."""


class BrowserUnavailable(RuntimeError):
    """Playwright or its Chromium build is not installed."""


@dataclass(slots=True)
class FetchResult:
    """One page fetch, successful or not."""

    url: str
    final_url: str = ""
    status: int = 0
    html: str = ""
    error: str = ""
    duration_ms: int = 0
    blocked: bool = False

    @property
    def ok(self) -> bool:
        return bool(self.html) and not self.error and not self.blocked

    @property
    def bytes(self) -> int:
        return len(self.html)

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "finalUrl": self.final_url or self.url,
            "status": self.status,
            "bytes": self.bytes,
            "error": self.error,
            "blocked": self.blocked,
            "durationMs": self.duration_ms,
            "ok": self.ok,
        }


@dataclass(slots=True)
class BrowserOptions:
    """Everything the guest context is allowed to do."""

    user_agent: str = DEFAULT_USER_AGENT
    navigation_timeout_ms: int = 15_000
    idle_timeout_ms: int = 4_000
    """Extra wait for the network to settle after the DOM is ready. Several
    of the sources render their content with JavaScript; without this they
    return a navigation shell and nothing else."""

    max_html_chars: int = 900_000
    """What is kept from a page, not what is downloaded. Result pages of over
    a megabyte are ordinary and the tail is markup."""

    concurrency: int = 2
    block_resources: bool = True
    locale: str = "en-US"
    launch_timeout_seconds: float = 45.0


class CancelToken:
    """Cooperative cancellation, checked between every step of a search."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def reset(self) -> None:
        self._event.clear()


class Fetcher(Protocol):
    """What the engine needs from a browser.

    Narrow on purpose: the whole search pipeline above this line consumes HTML
    strings, so a test supplies saved pages by implementing two methods, and
    every stage after the fetch is exercised exactly as it runs in production.
    """

    def fetch(self, url: str, *, wait_for_idle: bool = True) -> FetchResult: ...

    def fetch_many(
        self, urls: Sequence[str], *, wait_for_idle: bool = True
    ) -> list[FetchResult]: ...


def looks_blocked(html: str, status: int) -> bool:
    """Did this page refuse us, whatever its status code said?"""
    if status and (status == 403 or status == 429 or status >= 500):
        return True
    if not html:
        return False
    window = html[:6000].lower()
    return any(marker in window for marker in _CHALLENGE_MARKERS)


class HeadlessBrowser:
    """A Chromium guest session, owned by a private event-loop thread."""

    def __init__(
        self,
        options: BrowserOptions | None = None,
        cancel: CancelToken | None = None,
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self._options = options or BrowserOptions()
        self._cancel = cancel or CancelToken()
        self._on_event = on_event
        self._lock = threading.RLock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._started_at = 0.0
        self._pages_fetched = 0
        self._closed = False

    # --- availability --------------------------------------------------------

    @staticmethod
    def available() -> bool:
        """Is the automation stack really usable?

        Two checks, and the second one matters more than it looks. Playwright
        is a thin Python package in front of a Node driver, and the two can be
        separated -- most obviously in a frozen build, where the module is
        collected by static analysis and the driver directory beside it is not.
        A packaged STC that answered "installed" and then failed on the first
        search would be reporting the wrong problem to the user.

        Deliberately cheap: launching Chromium to answer the question would
        cost a second and a process.
        """
        try:
            import playwright
            import playwright.async_api  # noqa: F401
        except Exception:
            return False
        try:
            root = Path(playwright.__file__).resolve().parent
        except Exception:  # pragma: no cover - defensive
            return False
        return (root / "driver" / "package").exists()

    @property
    def running(self) -> bool:
        return self._context is not None

    @property
    def pages_fetched(self) -> int:
        return self._pages_fetched

    # --- lifecycle -----------------------------------------------------------

    def start(self) -> None:
        """Launch Chromium and open the guest context. Idempotent."""
        with self._lock:
            if self._context is not None:
                return
            if not self.available():
                raise BrowserUnavailable(
                    "playwright is not installed; run: pip install playwright "
                    "&& python -m playwright install chromium"
                )
            self._closed = False
            self._emit("BROWSER_STARTED", {})
            self._loop = asyncio.new_event_loop()
            self._thread = threading.Thread(
                target=self._run_loop, name="stc-browser", daemon=True
            )
            self._thread.start()
            started = time.monotonic()
            try:
                self._await(self._start_async(), self._options.launch_timeout_seconds)
            except Exception as exc:
                self._teardown_thread()
                raise BrowserUnavailable(str(exc)) from exc
            self._started_at = time.monotonic()
            self._emit("BROWSER_READY", {"startupMs": int((self._started_at - started) * 1000)})

    def close(self) -> None:
        """Release Chromium and the loop thread. Safe to call at any time."""
        with self._lock:
            if self._loop is None:
                return
            if self._context is not None:
                try:
                    self._await(self._close_async(), 15.0)
                except Exception:
                    _log.warning("Browser did not close cleanly", exc_info=True)
            self._context = None
            self._browser = None
            self._playwright = None
            self._teardown_thread()
            self._closed = True
            self._emit("BROWSER_CLOSED", {"pages": self._pages_fetched})

    def __enter__(self) -> HeadlessBrowser:
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # --- fetching ------------------------------------------------------------

    def fetch(self, url: str, *, wait_for_idle: bool = True) -> FetchResult:
        results = self.fetch_many([url], wait_for_idle=wait_for_idle)
        return results[0] if results else FetchResult(url=url, error="no result")

    def fetch_many(
        self, urls: Sequence[str], *, wait_for_idle: bool = True
    ) -> list[FetchResult]:
        """Fetch several pages with bounded concurrency, in the given order.

        Never raises: a page that fails comes back as a `FetchResult` carrying
        the reason, because one dead link must not lose the other nine.
        """
        targets = list(urls)
        if not targets:
            return []
        if self._cancel.cancelled:
            return [FetchResult(url=url, error="cancelled") for url in targets]

        unsafe = {url for url in targets if not is_safe_url(url)}
        safe = [url for url in targets if url not in unsafe]

        fetched: dict[str, FetchResult] = {
            url: FetchResult(url=url, error="unsafe url") for url in unsafe
        }
        if safe:
            self.start()
            budget = (
                self._options.navigation_timeout_ms + self._options.idle_timeout_ms
            ) / 1000.0 * (len(safe) / max(1, self._options.concurrency) + 2)
            try:
                results = self._await(self._fetch_many_async(safe, wait_for_idle), budget)
            except Exception as exc:
                _log.warning("Batch fetch failed: %s", exc)
                results = [FetchResult(url=url, error=str(exc)[:120]) for url in safe]
            for result in results:
                fetched[result.url] = result

        return [fetched.get(url, FetchResult(url=url, error="no result")) for url in targets]

    # --- the loop thread -----------------------------------------------------

    def _run_loop(self) -> None:
        assert self._loop is not None
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _await(self, coro: Any, timeout: float) -> Any:
        loop = self._loop
        if loop is None:
            raise BrowserUnavailable("the browser session is not running")
        future = asyncio.run_coroutine_threadsafe(coro, loop)
        try:
            return future.result(timeout)
        except TimeoutError:
            future.cancel()
            raise

    def _teardown_thread(self) -> None:
        loop, thread = self._loop, self._thread
        self._loop, self._thread = None, None
        if loop is not None:
            loop.call_soon_threadsafe(loop.stop)
        if thread is not None:
            thread.join(timeout=10)
        if loop is not None and not loop.is_running():
            try:
                loop.close()
            except Exception:  # pragma: no cover - defensive
                pass

    # --- async internals -----------------------------------------------------

    async def _start_async(self) -> None:
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=True,
            args=[
                "--disable-gpu",
                "--disable-dev-shm-usage",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
                "--mute-audio",
            ],
        )
        # No storage state, no permissions, no downloads: the guest context
        # starts empty and is discarded whole.
        self._context = await self._browser.new_context(
            user_agent=self._options.user_agent,
            locale=self._options.locale,
            accept_downloads=False,
            java_script_enabled=True,
            bypass_csp=False,
            extra_http_headers={
                "Accept-Language": "en-US,en;q=0.9",
                "Accept": (
                    "text/html,application/xhtml+xml,application/xml;q=0.9,"
                    "*/*;q=0.8"
                ),
                "Upgrade-Insecure-Requests": "1",
            },
        )
        self._context.set_default_navigation_timeout(self._options.navigation_timeout_ms)
        self._context.set_default_timeout(self._options.navigation_timeout_ms)
        if self._options.block_resources:
            await self._context.route("**/*", self._route)

    async def _route(self, route: Any, request: Any) -> None:
        try:
            if request.resource_type in BLOCKED_RESOURCE_TYPES:
                await route.abort()
            else:
                await route.continue_()
        except Exception:  # pragma: no cover - the page may already be gone
            pass

    async def _close_async(self) -> None:
        for closer in (self._context, self._browser):
            if closer is not None:
                try:
                    await closer.close()
                except Exception:
                    pass
        if self._playwright is not None:
            try:
                await self._playwright.stop()
            except Exception:
                pass

    async def _fetch_many_async(
        self, urls: Sequence[str], wait_for_idle: bool
    ) -> list[FetchResult]:
        semaphore = asyncio.Semaphore(max(1, self._options.concurrency))
        tasks = [self._fetch_one(url, wait_for_idle, semaphore) for url in urls]
        return list(await asyncio.gather(*tasks))

    async def _fetch_one(
        self, url: str, wait_for_idle: bool, semaphore: asyncio.Semaphore
    ) -> FetchResult:
        async with semaphore:
            if self._cancel.cancelled:
                return FetchResult(url=url, error="cancelled")
            started = time.monotonic()
            page = None
            try:
                page = await self._context.new_page()
                response = await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=self._options.navigation_timeout_ms,
                )
                if wait_for_idle and self._options.idle_timeout_ms > 0:
                    try:
                        await page.wait_for_load_state(
                            "networkidle", timeout=self._options.idle_timeout_ms
                        )
                    except Exception:
                        # A page that never goes idle (adverts, sockets) is
                        # normal. What is on screen by now is what we read.
                        pass
                html = await page.content()
                status = response.status if response is not None else 0
                final_url = page.url or url
                if len(html) > self._options.max_html_chars:
                    html = html[: self._options.max_html_chars]
                self._pages_fetched += 1
                return FetchResult(
                    url=url,
                    final_url=final_url,
                    status=status,
                    html=html,
                    blocked=looks_blocked(html, status),
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            except Exception as exc:
                name = type(exc).__name__
                message = str(exc).splitlines()[0][:140] if str(exc) else name
                return FetchResult(
                    url=url,
                    error=f"{name}: {message}",
                    duration_ms=int((time.monotonic() - started) * 1000),
                )
            finally:
                if page is not None:
                    try:
                        await page.close()
                    except Exception:
                        pass

    def _emit(self, event: str, fields: dict[str, Any]) -> None:
        if self._on_event is not None:
            try:
                self._on_event(event, fields)
            except Exception:  # pragma: no cover - logging must not break a fetch
                _log.debug("Browser event hook failed", exc_info=True)


class StaticFetcher:
    """A fetcher backed by a dictionary of saved pages.

    Not a test double bolted on afterwards: it is the reason every stage above
    the browser takes HTML rather than a page object. The engine, the
    providers, the adapters, extraction, ranking and grouping all run against
    it unchanged, which is what makes the pipeline testable with no network.
    """

    def __init__(self, pages: dict[str, str], status: int = 200) -> None:
        self._pages = dict(pages)
        self._status = status
        self.requested: list[str] = []
        self.closed = False

    def fetch(self, url: str, *, wait_for_idle: bool = True) -> FetchResult:
        self.requested.append(url)
        if not is_safe_url(url):
            return FetchResult(url=url, error="unsafe url")
        html = self._pages.get(url)
        if html is None:
            for key, value in self._pages.items():
                if url.startswith(key):
                    html = value
                    break
        if html is None:
            return FetchResult(url=url, status=404, error="not found")
        return FetchResult(
            url=url,
            final_url=url,
            status=self._status,
            html=html,
            blocked=looks_blocked(html, self._status),
            duration_ms=1,
        )

    def fetch_many(
        self, urls: Sequence[str], *, wait_for_idle: bool = True
    ) -> list[FetchResult]:
        return [self.fetch(url, wait_for_idle=wait_for_idle) for url in urls]

    def close(self) -> None:
        self.closed = True


@dataclass(slots=True)
class BrowserStats:
    """What one session cost, for the lifecycle log."""

    started: bool = False
    pages: int = 0
    startup_ms: int = 0
    errors: list[str] = field(default_factory=list)
