"""The installed-application index.

STC resolves "open chrome" by looking the name up in an index built from the
Start Menu, not by guessing an executable path. Start Menu shortcuts are the
right source because they are exactly the set of applications the user has
chosen to have on this machine, they carry human-readable names, and reading
them needs no registry spelunking or elevation.

The index is a **cache**: it is rebuilt on demand and persisted to the data
directory so startup never waits for a filesystem scan.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path

from stc.core.logging_setup import get_logger
from stc.winint.platform_check import is_windows

_log = get_logger("winint.app_index")

# Well-known applications get aliases so common spoken names resolve even when
# the shortcut is called something else ("Google Chrome" vs "chrome").
_ALIASES: dict[str, tuple[str, ...]] = {
    "chrome": ("google chrome",),
    "edge": ("microsoft edge",),
    "word": ("microsoft word", "winword"),
    "excel": ("microsoft excel",),
    "powerpoint": ("microsoft powerpoint",),
    "outlook": ("microsoft outlook",),
    "vscode": ("visual studio code", "code"),
    "explorer": ("file explorer", "windows explorer"),
    "terminal": ("windows terminal",),
    "cmd": ("command prompt",),
    "calc": ("calculator",),
    "notepad": ("notepad",),
}

_MAX_SCAN_DEPTH = 4


@dataclass(frozen=True, slots=True)
class IndexedApp:
    name: str
    """Display name, as the user would say it."""

    target: str
    """The .lnk path. Launching goes through the shortcut, which carries the
    working directory and arguments the installer intended."""

    source: str = "start_menu"


class ApplicationIndex:
    def __init__(self, cache_file: Path, refresh_hours: int = 24) -> None:
        self._cache_file = cache_file
        self._refresh_after = timedelta(hours=refresh_hours)
        self._apps: list[IndexedApp] = []
        self._loaded = False

    # --- lifecycle -----------------------------------------------------------

    def ensure_loaded(self) -> None:
        """Load from cache, rebuilding only when missing or stale.

        Called lazily on the first OPEN_APPLICATION, never at startup — the
        scan costs hundreds of milliseconds on a mechanical disk.
        """
        if self._loaded:
            return
        if self._load_cache():
            self._loaded = True
            return
        self.rebuild()

    def _load_cache(self) -> bool:
        if not self._cache_file.exists():
            return False
        age = datetime.now() - datetime.fromtimestamp(self._cache_file.stat().st_mtime)
        if age > self._refresh_after:
            _log.debug("Application index is stale (%s old)", age)
            return False
        try:
            payload = json.loads(self._cache_file.read_text(encoding="utf-8"))
            self._apps = [IndexedApp(**entry) for entry in payload.get("apps", [])]
        except (OSError, json.JSONDecodeError, TypeError):
            _log.warning("Application index cache unreadable; will rebuild")
            return False
        _log.debug("Loaded %d applications from cache", len(self._apps))
        return True

    def release(self) -> int:
        """Drop the in-memory index, keeping the file it came from.

        Called by the resource manager under memory pressure. It is a pure
        cache: the next lookup reads the JSON back, which costs a few
        milliseconds and no rescan. Returns how many entries were released, so
        the caller can say something truthful about it.
        """
        released = len(self._apps)
        self._apps = []
        self._loaded = False
        if released:
            _log.debug("Released %d indexed applications", released)
        return released

    def rebuild(self) -> int:
        """Rescan the Start Menu. Returns the number of applications found."""
        self._apps = list(self._scan()) if is_windows() else []
        self._loaded = True
        try:
            self._cache_file.parent.mkdir(parents=True, exist_ok=True)
            self._cache_file.write_text(
                json.dumps({"apps": [asdict(app) for app in self._apps]}, indent=1),
                encoding="utf-8",
            )
        except OSError:
            _log.warning("Could not persist the application index")
        _log.info("Indexed %d applications", len(self._apps))
        return len(self._apps)

    @staticmethod
    def _scan() -> list[IndexedApp]:
        roots = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
            Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        ]
        seen: dict[str, IndexedApp] = {}

        for root in roots:
            if not root.is_dir():
                continue
            for shortcut in root.rglob("*.lnk"):
                # Bound the walk: some vendors nest deep trees of uninstallers.
                if len(shortcut.relative_to(root).parts) > _MAX_SCAN_DEPTH:
                    continue
                name = shortcut.stem
                lowered = name.lower()
                if any(word in lowered for word in ("uninstall", "readme", "help", "website")):
                    continue
                seen.setdefault(lowered, IndexedApp(name=name, target=str(shortcut)))

        return sorted(seen.values(), key=lambda app: app.name.lower())

    # --- lookup --------------------------------------------------------------

    def find(self, spoken_name: str) -> IndexedApp | None:
        """Resolve a spoken application name to an indexed shortcut.

        Matching widens in stages — exact, alias, prefix, substring — and stops
        at the first stage that yields exactly one candidate. A stage with
        several candidates is ambiguous, so it declines rather than picking one.
        """
        self.ensure_loaded()
        query = (spoken_name or "").strip().lower()
        if not query:
            return None

        by_name = {app.name.lower(): app for app in self._apps}

        if query in by_name:
            return by_name[query]

        for canonical, aliases in _ALIASES.items():
            if query == canonical or query in aliases:
                for candidate in (canonical, *aliases):
                    if candidate in by_name:
                        return by_name[candidate]
                    prefixed = [a for a in self._apps if a.name.lower().startswith(candidate)]
                    if len(prefixed) == 1:
                        return prefixed[0]

        prefixed = [app for app in self._apps if app.name.lower().startswith(query)]
        if len(prefixed) == 1:
            return prefixed[0]

        contained = [app for app in self._apps if query in app.name.lower()]
        if len(contained) == 1:
            return contained[0]

        _log.debug("No unique application match for %r (%d candidates)", query, len(contained))
        return None

    def search(self, fragment: str, limit: int = 10) -> list[IndexedApp]:
        self.ensure_loaded()
        query = (fragment or "").strip().lower()
        if not query:
            return []
        return [app for app in self._apps if query in app.name.lower()][:limit]

    def all(self) -> list[IndexedApp]:
        self.ensure_loaded()
        return list(self._apps)
