"""Navigation state.

The page the user is on is application state, not view state, because commands
("go to projects") change it too. Keeping it here means the sidebar, the
command pipeline and the search palette all drive one source of truth.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from stc.bridge.base import BridgeObject, guarded
from stc.core.logging_setup import get_logger

_log = get_logger("bridge.navigation")

# Page id -> (label, Material Symbols icon name, in the sidebar?)
PAGES: dict[str, tuple[str, str, bool]] = {
    "dashboard": ("Home", "dashboard", True),
    "assistant": ("Assistant", "auto_awesome", True),
    "commands": ("Commands", "menu_book", True),
    "projects": ("Projects", "folder_open", True),
    "tasks": ("Tasks", "task_alt", True),
    "calendar": ("Calendar", "calendar_month", True),
    "operations": ("Operations", "settings_input_component", True),
    "applications": ("Applications", "apps", True),
    "resources": ("Resources", "link", True),
    "notes": ("Notes", "edit_note", True),
    "activity": ("Activity", "history", True),
    "notifications": ("Notifications", "notifications", False),
    "search": ("Search", "search", False),
    "settings": ("Settings", "settings", False),
}

DEFAULT_PAGE = "dashboard"


class NavigationBridge(BridgeObject):
    currentPageChanged = Signal(str)
    navigationRequested = Signal(str, "QVariant")
    """Emitted when a command asks for a page, carrying any payload (a task id
    to reveal, a project to open). The shell listens and scrolls accordingly."""

    def __init__(self, start_page: str = DEFAULT_PAGE) -> None:
        super().__init__()
        self._current = start_page if start_page in PAGES else DEFAULT_PAGE
        self._history: list[str] = [self._current]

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
        self._current = page_id
        self._history.append(page_id)
        del self._history[:-20]
        self.currentPageChanged.emit(page_id)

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
