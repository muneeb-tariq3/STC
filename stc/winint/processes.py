"""Running-process inspection and closing.

CLOSE_APPLICATION asks a window to close; it does not kill a process. The
distinction matters: terminating a process discards unsaved work without
warning, which is not something a voice command should ever be able to do.

The escalation ladder is:

1. Post ``WM_CLOSE`` to the application's top-level windows (a graceful close;
   the app may still prompt to save).
2. If pywin32 is unavailable, fall back to :meth:`psutil.Process.terminate`,
   which is still a request rather than a kill.

``Process.kill`` is deliberately never called, and no protected system process
is ever targeted.
"""

from __future__ import annotations

from dataclasses import dataclass

from stc.core.errors import WindowsIntegrationError
from stc.core.logging_setup import get_logger
from stc.winint.platform_check import has_psutil, has_pywin32, is_windows

_log = get_logger("winint.processes")

# Closing these would destabilise the session, so they are never targets.
PROTECTED_PROCESSES = frozenset({
    "system", "system idle process", "registry", "smss.exe", "csrss.exe",
    "wininit.exe", "winlogon.exe", "services.exe", "lsass.exe", "svchost.exe",
    "dwm.exe", "explorer.exe", "ctfmon.exe", "fontdrvhost.exe", "sihost.exe",
    "runtimebroker.exe", "python.exe", "pythonw.exe",
})


@dataclass(frozen=True, slots=True)
class RunningProcess:
    pid: int
    name: str
    window_title: str = ""


def list_processes_with_windows() -> list[RunningProcess]:
    """Processes that own a visible top-level window.

    Windowed processes are the only sensible targets for "close X" — the user
    means the thing they can see, not a background service.
    """
    if not is_windows() or not has_pywin32():
        return []

    import win32gui
    import win32process

    found: dict[int, RunningProcess] = {}

    def callback(hwnd: int, _: object) -> bool:
        if not win32gui.IsWindowVisible(hwnd):
            return True
        title = win32gui.GetWindowText(hwnd)
        if not title:
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            return True
        found.setdefault(pid, RunningProcess(pid=pid, name=_name_for(pid), window_title=title))
        return True

    win32gui.EnumWindows(callback, None)
    return list(found.values())


def _name_for(pid: int) -> str:
    if not has_psutil():
        return ""
    import psutil

    try:
        return psutil.Process(pid).name()
    except Exception:
        return ""


def matches_name(spoken_name: str, process: RunningProcess) -> bool:
    """Whether `process` is what someone saying `spoken_name` meant.

    Extracted from :func:`find_by_name` so the Applications page can mark an
    indexed application "running" using the *same* predicate that CLOSE will
    later resolve against. A badge that disagrees with what the button does is
    worse than no badge.
    """
    query = (spoken_name or "").strip().lower()
    if not query:
        return False
    name = process.name.lower().removesuffix(".exe")
    return query == name or query in process.window_title.lower() or name.startswith(query)


def find_by_name(
    spoken_name: str, processes: list[RunningProcess] | None = None
) -> list[RunningProcess]:
    """Match a spoken application name against windowed processes.

    `processes` lets a caller that already enumerated the window list reuse it.
    Enumerating once and testing many names is the difference between one
    ``EnumWindows`` pass and one per application on the page.
    """
    if not (spoken_name or "").strip():
        return []
    candidates = list_processes_with_windows() if processes is None else processes
    return [process for process in candidates if matches_name(spoken_name, process)]


def find_by_pid(
    pid: int, processes: list[RunningProcess] | None = None
) -> RunningProcess | None:
    """Look up a live windowed process by id.

    Closing from the Applications page goes through this rather than through a
    name, because a name is ambiguous the moment two windows of one program are
    open. Re-enumerating here is the point: a pid the UI captured seconds ago
    may since have exited, and closing *some other* process that inherited the
    number would be the worst possible outcome.
    """
    candidates = list_processes_with_windows() if processes is None else processes
    return next((process for process in candidates if process.pid == pid), None)


def close_process(process: RunningProcess) -> bool:
    """Ask an application to close. Returns True when the request was sent."""
    if process.name.lower() in PROTECTED_PROCESSES:
        raise WindowsIntegrationError(
            "I won't close that — it's part of Windows.",
            detail=f"protected process: {process.name}",
        )

    if is_windows() and has_pywin32():
        return _post_close_messages(process.pid)

    if has_psutil():
        import psutil

        try:
            psutil.Process(process.pid).terminate()
        except Exception as exc:
            raise WindowsIntegrationError(
                "I couldn't close that application.", detail=f"pid {process.pid}: {exc}"
            ) from exc
        _log.info("Requested termination of pid %d (%s)", process.pid, process.name)
        return True

    raise WindowsIntegrationError(
        "I can't control other applications on this system.",
        detail="neither pywin32 nor psutil available",
    )


def _post_close_messages(pid: int) -> bool:
    import win32con
    import win32gui
    import win32process

    posted = False

    def callback(hwnd: int, _: object) -> bool:
        nonlocal posted
        if not win32gui.IsWindowVisible(hwnd):
            return True
        try:
            _, window_pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            return True
        if window_pid == pid:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            posted = True
        return True

    win32gui.EnumWindows(callback, None)
    if posted:
        _log.info("Sent WM_CLOSE to pid %d", pid)
    return posted
