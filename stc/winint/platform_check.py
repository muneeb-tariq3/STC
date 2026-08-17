"""Platform capability detection.

Keeps every "are we actually on Windows, and is pywin32 present?" test in one
place so the rest of the package can assume its preconditions.
"""

from __future__ import annotations

import sys
from functools import lru_cache

from stc.core.errors import WindowsIntegrationError


def is_windows() -> bool:
    return sys.platform == "win32"


@lru_cache(maxsize=1)
def has_pywin32() -> bool:
    """True when the optional pywin32 extras are importable."""
    if not is_windows():
        return False
    try:
        import win32api  # noqa: F401
        import win32con  # noqa: F401
        import win32gui  # noqa: F401
    except ImportError:
        return False
    return True


@lru_cache(maxsize=1)
def has_psutil() -> bool:
    try:
        import psutil  # noqa: F401
    except ImportError:
        return False
    return True


def require_windows(feature: str) -> None:
    """Guard for calls that cannot work off Windows."""
    if not is_windows():
        raise WindowsIntegrationError(
            "That only works on Windows.",
            detail=f"{feature} requires win32; running on {sys.platform}",
        )


def capabilities() -> dict[str, bool]:
    """What this machine actually supports — surfaced on the Settings page."""
    return {
        "windows": is_windows(),
        "pywin32": has_pywin32(),
        "psutil": has_psutil(),
    }
