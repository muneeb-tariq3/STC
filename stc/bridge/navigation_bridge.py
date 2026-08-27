"""Navigation state.

The page the user is on is application state, not view state, because commands
("go to projects") change it too. Keeping it here means the sidebar, the
command pipeline and the search palette all drive one source of truth.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from stc.bridge.base import BridgeObject, guarded
from stc.core.logging_setup import get_logger
from stc.runtime.arbiter import ModelArbiter
from stc.runtime.resource_manager import ResourceManager

_log = get_logger("bridge.navigation")

# Page id -> (label, Material Symbols icon name, in the sidebar?)
PAGES: dict[str, tuple[str, str, bool]] = {
    "dashboard": ("Home", "dashboard", True),
    "assistant": ("Assistant", "auto_awesome", True),
    "chatbot": ("Titan", "forum", True),
    "commands": ("Commands", "menu_book", True),
    "projects": ("Projects", "folder_open", True),
    "tasks": ("Tasks", "task_alt", True),
    "calendar": ("Calendar", "calendar_month", True),
    "operations": ("Operations", "settings_input_component", True),
    "applications": ("Applications", "apps", True),
    "resources": ("Resources", "link", True),
    "notes": ("Notes", "edit_note", True),
    "activity": ("Activity", "history", True),
    "research": ("Research", "travel_explore", True),
    "notifications": ("Notifications", "notifications", False),
    "search": ("Search", "search", False),
    "settings": ("Settings", "settings", False),
}

DEFAULT_PAGE = "dashboard"

MODEL_PAGES: dict[str, str] = {
    "assistant": "assistant",
    "chatbot": "chatbot",
}
"""Page id -> the model role that page belongs to.

Only these two pages have a model behind them, and opening one is what makes
the *other* one's model surplus. Everything else in STC needs no model at all,
so navigating to Tasks forces nothing: the idle rule releases whatever is
resident soon enough, and unloading a model the user is about to come back to
would trade a two-minute reload for thirty seconds of memory."""


class NavigationBridge(BridgeObject):
    currentPageChanged = Signal(str)
    navigationRequested = Signal(str, "QVariant")
    """Emitted when a command asks for a page, carrying any payload (a task id
    to reveal, a project to open). The shell listens and scrolls accordingly."""

    def __init__(
        self,
        start_page: str = DEFAULT_PAGE,
        resources: ResourceManager | None = None,
        arbiter: ModelArbiter | None = None,
    ) -> None:
        super().__init__()
        self._current = start_page if start_page in PAGES else DEFAULT_PAGE
        self._history: list[str] = [self._current]
        # Model exclusivity on page entry. Opening one of the two model pages
        # releases the other's model -- it does *not* load its own, which
        # stays absent until a request actually needs it. Optional so the
        # bridge remains constructible alone.
        self._arbiter = arbiter
        # Optional so the bridge stays constructible on its own in tests. When
        # present, this is how the one resident page is accounted for: the
        # shell reports each load and unload, and the manager does the
        # measuring and the logging. Neither the shell nor this bridge decides
        # anything about memory.
        self._resources = resources

    # --- properties ----------------------------------------------------------

    def _get_current(self) -> str:
        return self._current

    currentPage = Property(str, _get_current, notify=currentPageChanged)

    @Property("QVariant", constant=True)
    def pages(self) -> list[dict[str, object]]:
        """The full page catalogue, for the sidebar to render."""
        return [
            {"id": page_id, "label": label, "icon": icon, "inSidebar": in_sidebar}
            for page_id, (label, icon, in_sidebar) in PAGES.items()
        ]

    @Property("QVariant", constant=True)
    def sidebarPages(self) -> list[dict[str, object]]:
        return [page for page in self.pages if page["inSidebar"]]

    @Property(bool, notify=currentPageChanged)
    def canGoBack(self) -> bool:
        return len(self._history) > 1

    # --- slots ---------------------------------------------------------------

    @Slot(str)
    @Slot(str, "QVariant")
    @guarded
    def navigate(self, page_id: str, payload: object = None) -> None:
        """Move to a page. Unknown ids are ignored, not guessed at."""
        if page_id not in PAGES:
            _log.warning("Ignored navigation to unknown page %r", page_id)
            return

        # Unwrapped for the same reason as the command payload: a QML object
        # literal is a QJSValue, and a listener reading `payload["taskId"]`
        # would fail on one.
        self.navigationRequested.emit(page_id, self.from_qml(payload))

        if page_id == self._current:
            return

        # Measured here rather than in QML: this is the last moment at which
        # the outgoing page is still in memory, so it is the only place a
        # truthful "RAM before" reading can be taken.
        if self._resources is not None:
            self._resources.begin_transition(self._current, page_id)

        self._current = page_id
        self._history.append(page_id)
        del self._history[:-20]
        self.currentPageChanged.emit(page_id)
        self._enforce_exclusivity(page_id)

    def _enforce_exclusivity(self, page_id: str) -> None:
        """Release the other model page's model, if there is one to release.

        Called after the page change rather than before it, and never
        blocking: a model that is mid-generation is left alone and marked, and
        the housekeeping tick releases it when the work finishes. Navigation
        must not wait on inference, and inference must not be killed by
        navigation -- those are the same rule seen from two sides.
        """
        role = MODEL_PAGES.get(page_id)
        if role is None or self._arbiter is None:
            return
        try:
            released = self._arbiter.request_exclusive(role, f"opened {page_id}")
        except Exception:  # pragma: no cover - defensive
            _log.exception("Model exclusivity failed on entering %s", page_id)
            return
        if released:
            _log.info("Released %s on entering %s", ", ".join(released), page_id)

    @Slot(str, int)
    @guarded
    def pageLoaded(self, page_id: str, duration_ms: int = 0) -> None:
        """The shell finished instantiating a page.

        Called from `Main.qml` when the page Loader reaches `Ready`, which is
        the only moment at which the page's cost is actually resident.
        """
        if self._resources is not None:
            self._resources.note_page_load(page_id, "navigation", int(duration_ms))

    @Slot(str, str)
    @guarded
    def pageUnloaded(self, page_id: str, reason: str = "navigation") -> None:
        """The shell released the previous page's QML item."""
        if self._resources is not None:
            self._resources.note_page_unload(page_id, reason)

    @Slot(result=str)
    @guarded(default="")
    def activePage(self) -> str:
        """Which page is resident, as the resource manager sees it.

        Not the same question as `currentPage`: between an unload and the next
        load — a window of a few milliseconds — nothing is resident at all.
        That distinction is what the lifecycle test asserts on.
        """
        return self._resources.active_page if self._resources is not None else self._current

    @Slot()
    @guarded
    def back(self) -> None:
        if len(self._history) <= 1:
            return
        self._history.pop()
        self._current = self._history[-1]
        self.currentPageChanged.emit(self._current)

    @Slot(str, result=str)
    @guarded
    def labelFor(self, page_id: str) -> str:
        entry = PAGES.get(page_id)
        return entry[0] if entry else ""
