"""Windows integration facade — the only door to the operating system.

Handlers call this service; this service calls `stc.winint`. Nothing else may.
Every method here does the same three things in the same order:

1. **Permission** — is this class of action enabled in settings?
2. **Resolution** — does the requested name map to something known? Registered
   resources first (the user said what they meant), then the application index.
3. **Action** — hand the resolved, concrete target to `stc.winint`.

Step 2 is why a target invented by the local model cannot be opened: an
unresolvable name produces "I don't know that one", not a filesystem probe.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stc.core.config import WindowsConfig
from stc.core.errors import WindowsIntegrationError
from stc.core.logging_setup import get_logger
from stc.core.paths import AppPaths
from stc.models.activity import ActivityCategory
from stc.models.resource import ResourceKind
from stc.services.activity_service import ActivityService
from stc.services.resource_service import ResourceService
from stc.services.settings_service import SettingsService
from stc.winint import launcher, processes
from stc.winint.app_index import ApplicationIndex
from stc.winint.platform_check import capabilities

_log = get_logger("services.system")


class SystemService:
    def __init__(
        self,
        config: WindowsConfig,
        paths: AppPaths,
        resources: ResourceService,
        settings: SettingsService,
        activity: ActivityService,
    ) -> None:
        self._config = config
        self._resources = resources
        self._settings = settings
        self._activity = activity
        self._index = ApplicationIndex(
            paths.cache_dir / "application_index.json",
            refresh_hours=config.app_index_refresh_hours,
        )

    # --- capability ----------------------------------------------------------

    def capabilities(self) -> dict[str, Any]:
        """What this machine supports — shown on the Settings page."""
        return {
            **capabilities(),
            "appLaunch": self._allowed("system.allow_app_launch"),
            "appClose": self._allowed("system.allow_app_close"),
        }

    def _allowed(self, setting_key: str) -> bool:
        try:
            return bool(self._settings.get(setting_key))
        except Exception:
            return False

    # --- applications --------------------------------------------------------

    def open_application(self, name: str) -> str:
        """Launch an application by spoken name. Returns what was launched."""
        if (not self._config.allow_application_launch
                or not self._allowed("system.allow_app_launch")):
            raise WindowsIntegrationError("Launching applications is turned off.")

        # A user-registered resource always wins: it is an explicit statement
        # of what this name means on this machine.
        resource = self._resources.find(name, kind=ResourceKind.APPLICATION)
        if resource is not None:
            launcher.open_path(Path(resource.target))
            self._resources.record_use(resource.id)
            self._log_action("open_application", resource.name)
            return resource.name

        app = self._index.find(name)
        if app is None:
            raise WindowsIntegrationError(
                f"I couldn't find an application called “{name}”.",
                detail="no index or resource match",
            )

        launcher.launch_shortcut(app.target)
        self._log_action("open_application", app.name)
        return app.name

    def close_application(self, name: str, pid: int | None = None) -> str:
        """Ask an application to close. Returns what was closed.

        `pid` is the Applications page pointing at a row it already listed. It
        is never reachable from an interpreted command — the validator drops it
        for anything the UI did not originate — because a number the model
        invented would name an arbitrary process.
        """
        if not self._config.allow_application_close or not self._allowed("system.allow_app_close"):
            raise WindowsIntegrationError("Closing applications is turned off.")

        if pid is not None:
            target = processes.find_by_pid(pid)
            if target is None:
                raise WindowsIntegrationError(
                    f"“{name}” isn't running any more.",
                    detail=f"pid {pid} owns no visible window",
                )
        else:
            matches = processes.find_by_name(name)
            if not matches:
                raise WindowsIntegrationError(f"“{name}” doesn't look like it's running.")
            if len(matches) > 1:
                titles = ", ".join(p.window_title[:30] for p in matches[:3])
                raise WindowsIntegrationError(
                    f"Several windows match “{name}”: {titles}. Which one?"
                )
            target = matches[0]

        processes.close_process(target)
        self._log_action("close_application", target.name or name)
        return target.window_title or target.name or name

    def list_applications(self, fragment: str = "", limit: int = 200) -> list[dict[str, Any]]:
        """Indexed applications, each flagged with whether it is running now.

        One ``EnumWindows`` pass covers the whole list; the running flag uses
        the same predicate CLOSE resolves against, so a row badged "Running"
        is one whose Close button will find something.
        """
        found = self._index.search(fragment, limit=limit) if fragment else self._index.all()[:limit]
        live = processes.list_processes_with_windows()
        return [
            {
                "name": app.name,
                "target": app.target,
                "running": any(processes.matches_name(app.name, p) for p in live),
            }
            for app in found
        ]

    def list_running_applications(self) -> list[dict[str, Any]]:
        """Processes owning a visible window — the only closeable things.

        Sorted by window title so the list does not reshuffle between refreshes
        just because Windows enumerated in a different order.
        """
        live = processes.list_processes_with_windows()
        return sorted(
            (
                {
                    "pid": process.pid,
                    "name": process.name.removesuffix(".exe") or process.window_title,
                    "title": process.window_title,
                    # Not "protected": that word is reserved in JavaScript, and
                    # a QML property named after it is a parse hazard.
                    "systemOwned": process.name.lower() in processes.PROTECTED_PROCESSES,
                }
                for process in live
            ),
            key=lambda entry: str(entry["title"]).lower(),
        )

    def release_caches(self) -> int:
        """Give up anything held only to be fast.

        Today that is the application index. The service keeps no other
        in-memory state, which is why this is one line and not a sweep.
        """
        return self._index.release()

    def refresh_application_index(self) -> int:
        """Rescan the Start Menu. Slow; always call from a worker thread."""
        return self._index.rebuild()

    # --- files, folders, the web ---------------------------------------------

    def open_folder(self, name: str) -> str:
        return self._open_resource(name, ResourceKind.FOLDER, "folder")

    def open_file(self, name: str) -> str:
        return self._open_resource(name, ResourceKind.FILE, "file")

    def _open_resource(self, name: str, kind: ResourceKind, label: str) -> str:
        if not self._config.allow_file_open:
            raise WindowsIntegrationError("Opening files is turned off.")

        resource = self._resources.find(name, kind=kind)
        if resource is None:
            # Deliberately no filesystem search fallback. Guessing which
            # "reports" folder was meant is how the wrong thing gets opened.
            raise WindowsIntegrationError(
                f"I don't know a {label} called “{name}”. "
                f"Add it under Resources and I'll remember it."
            )

        launcher.open_path(Path(resource.target))
        self._resources.record_use(resource.id)
        self._log_action(f"open_{label}", resource.name)
        return resource.name

    def open_url(self, url: str) -> str:
        if not self._config.allow_url_open:
            raise WindowsIntegrationError("Opening web addresses is turned off.")
        launcher.open_url(url)
        self._log_action("open_url", url)
        return url

    def web_search(self, query: str, engine: str | None = None) -> str:
        if not self._config.allow_url_open:
            raise WindowsIntegrationError("Web search is turned off.")
        chosen = engine or self._settings.get("system.search_engine")
        url = launcher.web_search(query, engine=chosen)
        self._log_action("web_search", query)
        return url

    # --- helpers -------------------------------------------------------------

    def _log_action(self, action: str, target: str) -> None:
        self._activity.record(
            ActivityCategory.SYSTEM, action, f"{action.replace('_', ' ').title()}: {target}",
            metadata={"target": target},
        )
