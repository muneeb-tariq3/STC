"""Theme state.

The *values* live in QML (`ui/Stc/Theme/Theme.qml`) because that is where they
are consumed and where hot reload makes them easy to tune. What lives here is
the **choice** — which theme, and whether motion is reduced — because that is a
persisted user preference and can be changed by a command.
"""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from stc.bridge.base import BridgeObject, guarded
from stc.core.logging_setup import get_logger
from stc.services.settings_service import SettingsService

_log = get_logger("bridge.theme")

VALID_THEMES = ("light", "dark", "system")


class ThemeBridge(BridgeObject):
    themeChanged = Signal(str)
    reducedMotionChanged = Signal(bool)
    densityChanged = Signal(str)

    def __init__(self, settings: SettingsService) -> None:
        super().__init__()
        self._settings = settings
        self._theme = str(settings.get("ui.theme"))
        self._reduced_motion = bool(settings.get("ui.reduced_motion"))
        self._density = str(settings.get("ui.density"))

    # --- properties ----------------------------------------------------------

    def _get_theme(self) -> str:
        return self._theme

    theme = Property(str, _get_theme, notify=themeChanged)

    def _get_reduced_motion(self) -> bool:
        return self._reduced_motion

    reducedMotion = Property(bool, _get_reduced_motion, notify=reducedMotionChanged)

    def _get_density(self) -> str:
        return self._density

    density = Property(str, _get_density, notify=densityChanged)

    @Property(bool, notify=themeChanged)
    def isDark(self) -> bool:
        """Resolved dark/light, with "system" mapped through the OS setting."""
        if self._theme == "dark":
            return True
        if self._theme == "light":
            return False
        return self._system_prefers_dark()

    # --- slots ---------------------------------------------------------------

    @Slot(str)
    @guarded
    def setTheme(self, theme: str) -> None:
        if theme not in VALID_THEMES or theme == self._theme:
            return
        self._theme = self._settings.set("ui.theme", theme)
        self.themeChanged.emit(self._theme)

    @Slot()
    @guarded
    def toggleTheme(self) -> None:
        self.setTheme("dark" if not self.isDark else "light")

    @Slot(bool)
    @guarded
    def setReducedMotion(self, reduced: bool) -> None:
        if reduced == self._reduced_motion:
            return
        self._reduced_motion = bool(self._settings.set("ui.reduced_motion", reduced))
        self.reducedMotionChanged.emit(self._reduced_motion)

    @Slot(str)
    @guarded
    def setDensity(self, density: str) -> None:
        if density == self._density:
            return
        self._density = str(self._settings.set("ui.density", density))
        self.densityChanged.emit(self._density)

    def apply_hardware_defaults(self, low_end: bool) -> None:
        """Turn motion down on machines that can't afford it.

        Called once at startup. Only ever *enables* reduced motion — a user who
        deliberately turned it off is not overridden on the next launch.
        """
        if low_end and not self._reduced_motion:
            _log.info("Low-end hardware detected; enabling reduced motion")
            self.setReducedMotion(True)

    @staticmethod
    def _system_prefers_dark() -> bool:
        try:
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QGuiApplication

            hints = QGuiApplication.styleHints()
            return hints.colorScheme() == Qt.ColorScheme.Dark
        except Exception:
            return False
