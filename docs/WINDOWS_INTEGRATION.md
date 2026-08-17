# Windows Integration Boundary

Everything that touches the operating system lives in `stc/winint/`, and
nothing there is reachable except through `SystemService`. To answer "what can
STC do to my machine?", read those two things — there is nowhere else to look.

---

## 1. The funnel

```
handler → SystemService → stc.winint → Windows API
```

`SystemService` does the same three things for every call, in this order:

1. **Permission** — is this class of action enabled in settings *and* config?
2. **Resolution** — does the name map to something known?
3. **Action** — hand the resolved, concrete target to `stc.winint`.

Step 2 is why a target invented by the model cannot be opened: an unresolvable
name yields "I don't know that one", not a filesystem probe.

---

## 2. Hard rules

**No shell.** Processes start through `os.startfile` or an argument *list*.
`shell=True` never appears anywhere in the codebase. A target containing
`&& del *.*` is inert text, not a second command.

**No arbitrary execution.** There is no "run this command" function, and none
may be added. The vocabulary contains no action that would call one.

**Allow-lists, not free text.** Applications resolve through the scanned Start
Menu index or a user-registered resource. Files and folders resolve *only*
through registered resources — there is deliberately **no filesystem-search
fallback**, because guessing which "reports" folder was meant is how the wrong
thing gets opened.

**Import-safe off Windows.** Modules import cleanly on any platform so tests
and static analysis run anywhere; calls fail with a clear message rather than
an `ImportError` at startup.

---

## 3. Capabilities

| Action | Resolution | Mechanism |
|---|---|---|
| `OPEN_APPLICATION` | Registered resource → Start Menu index | `os.startfile` on the `.lnk` |
| `CLOSE_APPLICATION` | Windowed processes matched by name/title | `WM_CLOSE` (see §5) |
| `OPEN_FOLDER` | Registered resource **only** | `os.startfile` |
| `OPEN_FILE` | Registered resource **only** | `os.startfile` |
| `OPEN_URL` | Validated http/https | `webbrowser.open` |
| `WEB_SEARCH` | URL-encoded into the chosen engine | `webbrowser.open` |

Search engines: DuckDuckGo (default), Google, Bing. No API keys, no paid
service — just a browser URL.

`os.startfile` is the correct primitive on Windows: it asks the shell to open
the item exactly as a double-click would, with no command line to quote and
therefore nothing to inject into.

The one direct process spawn is `explorer.exe /select,<path>`, with a fixed
executable, arguments as a list, and `shell=False`.

---

## 4. The application index

`stc/winint/app_index.py`. Built from **Start Menu shortcuts**, because they
are exactly the set of applications the user has chosen to have on this
machine, they carry human-readable names, and reading them needs no registry
spelunking and no elevation.

* Scans `%APPDATA%` and `%PROGRAMDATA%` Start Menu trees, depth-capped (some
  vendors nest deep trees of uninstallers) and filtered (`uninstall`, `readme`,
  `help`, `website`).
* Cached to `data/cache/application_index.json`, refreshed at most daily.
* Built on **first use**, never at startup — the scan costs hundreds of
  milliseconds on a mechanical disk. It runs on a worker thread.

Matching widens in stages — exact, alias, prefix, substring — and stops at the
first stage yielding **exactly one** candidate. A stage with several candidates
is ambiguous, so it declines rather than picking one. Aliases cover the gap
between what people say and what shortcuts are called ("chrome" → "Google
Chrome").

---

## 5. Closing applications

**`CLOSE_APPLICATION` asks a window to close; it does not kill a process.**
The distinction matters: terminating a process discards unsaved work without
warning, which is not something a voice command should ever be able to do.

Ladder:

1. Post `WM_CLOSE` to the application's visible top-level windows — a graceful
   close; the app may still prompt to save.
2. Without pywin32, fall back to `psutil.Process.terminate()` — still a
   request, not a kill.

`Process.kill()` is **never** called.

Only processes owning a **visible top-level window** are candidates: "close X"
means the thing the user can see, not a background service. A protected list
(`csrss`, `lsass`, `winlogon`, `dwm`, `explorer`, `svchost`, `python`, …) is
refused outright. Several matches produce a question, not a guess.

### Closing one window out of three

"Several matches produce a question" is right for a spoken command and useless
for the Applications page, where the user has *pointed at a row*. That page
passes the process id alongside the name, and `close_application` addresses
that window directly.

The id is safe for two independent reasons:

1. It is in the validator's `UI_ONLY_ENTITIES`, so only a real UI call site can
   supply one. An interpreted command asked to close Chrome would be guessing a
   number, and the number would name somebody's unsaved work. See
   [COMMAND_ARCHITECTURE.md](COMMAND_ARCHITECTURE.md) §4.
2. It is **re-enumerated before use**. The pid the page captured seconds ago
   may have exited, and Windows reuses numbers; closing whatever inherited it
   would be the worst outcome available. An id that owns no visible window now
   produces "that isn't running any more", not a close.

The protected list still applies with a pid, and the ladder is unchanged — it
is still `WM_CLOSE`, still a request the application may refuse.

### The two listings the page renders

`list_applications()` returns the Start Menu index with a `running` flag per
row; `list_running_applications()` returns windowed processes with their id,
title and a `systemOwned` flag. Both come from **one** `EnumWindows` pass —
testing forty application names against one snapshot rather than enumerating
the desktop forty times — and the running flag uses `processes.matches_name`,
the same predicate `find_by_name` resolves with. A row badged "Running" is
therefore one whose Close button will find something; a badge that disagreed
with the button would be worse than no badge.

(`systemOwned`, not `protected`: the latter is a reserved word in JavaScript
and a QML property named after it is a parse hazard.)

---

## 6. Permissions

Two independent gates, both must allow:

| Config (`WindowsConfig`) | Setting (user-facing) |
|---|---|
| `allow_application_launch` | `system.allow_app_launch` |
| `allow_application_close` | `system.allow_app_close` |
| `allow_file_open` | — |
| `allow_url_open` | — |

`CHANGE_SETTING` is `model_allowed=False`, so **the model cannot turn these on**
— it cannot widen the permissions that constrain it.

---

## 7. Validation before this layer

The validator has already refused, before `SystemService` is reached: non-http
schemes (including `javascript:` and `file:`), shell metacharacters in a
target, UNC paths, and `System32` / `SysWOW64` / `$Recycle.Bin` /
`System Volume Information`. A web-search *query* is screened for control
characters instead, because it is percent-encoded rather than interpolated.
See [COMMAND_ARCHITECTURE.md](COMMAND_ARCHITECTURE.md) §4.

---

## 8. Audit

Every system action writes an `activity` row with its target, and every command
writes a `command_history` row. "What did STC open, and when?" is answerable
from the database.

---

## 9. Optional dependencies

| Package | Needed for | Absent → |
|---|---|---|
| `pywin32` | `WM_CLOSE`, window enumeration | Falls back to `psutil.terminate()` |
| `psutil` | Process names, RAM/CPU sampling | Close unavailable; resource mode `UNKNOWN` |

`SystemService.capabilities()` reports what this machine actually supports, and
the Settings page shows it. A permanently dead control is noise, so the voice
toggle is hidden — not disabled — when unavailable.

---

## 10. Not in scope

Not implemented, and not to be added without an explicit decision: registry
editing, service control, shutdown/restart/sleep, user or permission changes,
scheduled task creation, arbitrary process spawning, window
positioning/resizing, clipboard monitoring, and global input hooks beyond the
push-to-talk hotkey.
