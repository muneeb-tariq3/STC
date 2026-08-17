"""Launching and opening.

Every function here takes an already-resolved, already-validated target. None
of them accept a command line, and none of them invoke a shell.
"""

from __future__ import annotations

import os
import subprocess
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

from stc.core.errors import WindowsIntegrationError
from stc.core.logging_setup import get_logger
from stc.winint.platform_check import is_windows

_log = get_logger("winint.launcher")

SEARCH_ENGINES = {
    "duckduckgo": "https://duckduckgo.com/?q={query}",
    "google": "https://www.google.com/search?q={query}",
    "bing": "https://www.bing.com/search?q={query}",
}


def open_path(path: Path | str) -> None:
    """Open a file or folder with its registered handler.

    ``os.startfile`` is the correct primitive on Windows: it asks the shell to
    open the item exactly as a double-click would, with no command line to
    quote and therefore nothing to inject into.
    """
    target = Path(path)
    if not target.exists():
        raise WindowsIntegrationError(
            "I couldn't find that on disk.", detail=f"missing path: {target}"
        )

    if not is_windows():
        raise WindowsIntegrationError(
            "That only works on Windows.", detail="open_path off win32"
        )

    try:
        os.startfile(str(target))  # noqa: S606 - no shell involved; see docstring
    except OSError as exc:
        raise WindowsIntegrationError(
            "Windows wouldn't open that.", detail=f"{target}: {exc}"
        ) from exc
    _log.info("Opened %s", target)


def launch_shortcut(shortcut_path: str) -> None:
    """Start an application via its Start Menu shortcut."""
    open_path(Path(shortcut_path))


def open_url(url: str) -> None:
    """Open a web address in the default browser.

    The scheme was already restricted to http/https by the validator; the
    prefix added here is for bare hosts like ``example.com``.
    """
    target = url if "://" in url else f"https://{url}"
    try:
        opened = webbrowser.open(target, new=2)
    except Exception as exc:  # webbrowser raises assorted OS errors
        raise WindowsIntegrationError(
            "I couldn't open your browser.", detail=f"{target}: {exc}"
        ) from exc
    if not opened:
        raise WindowsIntegrationError(
            "I couldn't open your browser.", detail=f"webbrowser declined {target}"
        )
    _log.info("Opened URL %s", target)


def web_search(query: str, engine: str = "duckduckgo") -> str:
    """Run a web search in the default browser. Returns the URL used."""
    template = SEARCH_ENGINES.get(engine, SEARCH_ENGINES["duckduckgo"])
    url = template.format(query=quote_plus(query))
    open_url(url)
    return url


def open_explorer_select(path: Path | str) -> None:
    """Open Explorer with a specific item selected.

    The one place STC spawns a process directly. Arguments are passed as a
    list, never a string, so ``explorer.exe`` receives the path as a single
    argument regardless of what it contains.
    """
    target = Path(path)
    if not is_windows():
        raise WindowsIntegrationError(
            "That only works on Windows.", detail="explorer off win32"
        )
    try:
        subprocess.run(  # noqa: S603 - fixed executable, list args, no shell
            ["explorer.exe", f"/select,{target}"],
            shell=False,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        raise WindowsIntegrationError(
            "I couldn't open Explorer.", detail=f"{target}: {exc}"
        ) from exc
