# Manual test checklist

Everything here is *already covered by automation* except where marked
**[MANUAL ONLY]** — those are the checks a human has to make because they need
eyes, ears, or a microphone.

Run against the installed build unless a test says otherwise.

Before starting:

| | |
|---|---|
| Build | `dist\installer\SmartTitanControls-0.1.0-setup.exe` |
| Data | `%LOCALAPPDATA%\SmartTitanControls` |
| Models | `%LOCALAPPDATA%\SmartTitanControls\models\` |
| AI needs | `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` (~2.4 GB) |
| Voice needs | `vosk-model-small-en-us-0.15\` (~50 MB) — **not currently present** |

---

## A. Navigation and shell

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| NAV-01 | Launch the app | Window opens on Home within ~2 s, no error dialog | |
| NAV-02 | Click each of the 10 sidebar items | Each page renders; the active item is highlighted | |
| NAV-03 | Click the bell icon in the header | Notifications page opens | |
| NAV-04 | Click the gear icon in the header | Settings page opens | |
| NAV-05 | Press `Ctrl+K` | Command palette opens with the cursor in the field | |
| NAV-06 | Type `proj` in the palette, press Enter on a result | Palette closes and the app navigates there | |
| NAV-07 | Press `Alt+Left` | Returns to the previous page | |
| NAV-08 | Press `Ctrl+,` | Settings page opens | |
| NAV-09 | **[MANUAL ONLY]** Resize the window to ~1000 px wide | Sidebar collapses to icons; no clipped text or overlap | |
| NAV-10 | **[MANUAL ONLY]** Resize to ~800 px wide | Calendar agenda moves below the month grid | |

## B. Appearance

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| APP-01 | **[MANUAL ONLY]** Settings → Theme → Dark | Whole app switches to dark; text stays readable everywhere | |
| APP-02 | **[MANUAL ONLY]** Visit all 13 pages in dark mode | No white-on-white or black-on-black; icons still visible | |
| APP-03 | Settings → Theme → System | Follows the Windows theme setting | |
| APP-04 | Settings → Reduced motion → on | Animations stop; cards lose their drop shadow | |
| APP-05 | **[MANUAL ONLY]** Hover a task row, a button, a nav item | Each shows a hover state within ~150 ms | |
| APP-06 | **[MANUAL ONLY]** Tab through a form | A visible indigo focus ring moves field to field | |

## C. Tasks — CRUD, validation, states

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| TSK-01 | Tasks page with no tasks | Empty state: "All clear" plus a New Task button | |
| TSK-02 | New Task → submit with an empty title | Inline error "A task needs a title."; nothing is created | |
| TSK-03 | New Task → title, priority Urgent, due Today, submit | Row appears immediately with an Urgent badge and today's date | |
| TSK-04 | Click the row's edit icon, change the title, save | Row shows the new title | |
| TSK-05 | Click the checkbox | Tick animates in; title strikes through; moves out of Open | |
| TSK-06 | Click the checkbox again | Task reopens | |
| TSK-07 | Click delete | Confirmation dialog naming the task; nothing deleted yet | |
| TSK-08 | Cancel the dialog | Dialog closes; task still there | |
| TSK-09 | Delete again → confirm | Row fades out; the gap closes smoothly | |
| TSK-10 | Switch the filter: Open / Today / Done / All | List and counts change to match | |
| TSK-11 | Create a task dated yesterday | Shows "Overdue" in red; the overdue badge appears | |
| TSK-12 | Assign tasks to a project, complete one | Projects page shows the progress bar move | |
| TSK-13 | Due-date chips: Today / Tomorrow / Next week | Field fills with the right date; clicking the active chip clears it | |
| TSK-14 | Type `2026-13-45` into the due date, save | Task saves with no due date rather than a bad one | |

## D. Projects

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| PRJ-01 | New Project with a name and description | Card appears in the grid | |
| PRJ-02 | Create a second project with the same name | Refused with a message; no duplicate | |
| PRJ-03 | Open a card | Edit dialog opens pre-filled | |
| PRJ-04 | Change status to On Hold | Card moves when the On Hold filter is selected | |
| PRJ-05 | Archive a project | Disappears from Active, appears under Archived | |
| PRJ-06 | Delete a project that has tasks → confirm | Project goes; **its tasks remain**, without a project | |
| PRJ-07 | **[MANUAL ONLY]** Widen/narrow the window | Grid reflows 3 → 2 → 1 columns | |

## E. Calendar

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| CAL-01 | Open Calendar | Current month; today outlined; agenda beside the grid | |
| CAL-02 | Click a day | Day highlights; agenda switches to it | |
| CAL-03 | Double-click a day | New Entry dialog opens with that date filled in | |
| CAL-04 | Create an entry at 14:00, 90 minutes, remind at 13:45 | Appears in the agenda showing 14:00–15:30 and a bell | |
| CAL-05 | Previous / Next month arrows | Month changes; grid keeps six rows (no jumping) | |
| CAL-06 | Today button | Returns to today and selects it | |
| CAL-07 | Edit an entry, change the date only | Time and duration are preserved | |
| CAL-08 | Delete an entry → confirm | Removed from grid and agenda | |
| CAL-09 | Day with 4+ entries | Shows three dots plus a count, not a row of dots | |
| CAL-10 | "Coming up" card | Lists the next five entries | |

## F. Notes, Resources, Operations, Activity, Notifications

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| NOT-01 | New Note with body only, no title | Saves; the first line becomes the title | |
| NOT-02 | Pin a note | Pin icon fills; note jumps to the front of the grid | |
| NOT-03 | Search box: type part of a note body | Grid filters as you type | |
| NOT-04 | Delete a note → confirm | Removed | |
| RES-01 | Add Resource: kind Folder, target a real folder path | Row appears with the path shown in full | |
| RES-02 | Click the open icon on that row | **Explorer opens that folder** | |
| RES-03 | Add a Website resource, click open | **Browser opens that address** (not the resource's name) | |
| RES-04 | Add a resource with an empty target | Inline error; nothing saved | |
| RES-05 | Filter by All / Folders / Files / Sites / Apps | Counts and list match | |
| RES-06 | Delete a resource → confirm | Removed; the real folder is untouched | |
| OPS-01 | Log Entry with amount `-1200.50`, currency USD | Row shows `-USD 1,200.50` in red, right-aligned | |
| OPS-02 | Log an entry with a positive amount | Shows in green with a `+` | |
| OPS-03 | Check the summary tiles | Inflow / Outflow / Net add up to the rows | |
| OPS-04 | Filter by status, then by category chip | Table narrows accordingly | |
| ACT-01 | Open Activity after doing the tests above | Entries grouped under Today, newest first | |
| ACT-02 | Filter by category | Only that category shows | |
| ACT-03 | Confirm there is no delete/clear control | Activity is read-only by design | |
| NTF-01 | Open Notifications with none raised | Empty state | |
| NTF-02 | After a reminder fires, open Notifications | Entry present, marked unread | |
| NTF-03 | Click it | Marks read and navigates to the calendar | |
| NTF-04 | Mark all read, then Clear | Badge clears; list empties | |

## G. Settings

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| SET-01 | Toggle every switch on the page, then off | Each holds its position; no switch snaps back | |
| SET-02 | Change every dropdown | Selection persists after leaving and returning | |
| SET-03 | Enter your name | Sidebar/greeting picks it up | |
| SET-04 | "This machine" card | Shows plausible memory, cores and mode | |
| SET-05 | Back up now | Message names the new backup; it appears in the list | |
| SET-06 | Export | Message names the export file; the file exists | |
| SET-07 | Restore a backup → confirm | Confirmation warns first; restore reports success | |
| SET-08 | Read the "Your data" subtitle | Shows your real data directory | |

## G2. Assistant page — AI input and web search

The web-search half needs no model and no network beyond your browser; the AI
half works without the model too, on the built-in phrasings.

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| ASK-01 | Open Assistant | Both cards render; the Ask field has focus; Ask and Search are greyed out | |
| ASK-02 | Press Ask with the field empty | Nothing happens — no result panel, no spinner | |
| ASK-03 | Type `add task review the budget tomorrow`, press Enter | Green result, "Matched by rule" badge, and the task is on the Tasks page due tomorrow | |
| ASK-04 | Click an example chip | The chip's text fills the field | |
| ASK-05 | Press Clear | Field and result panel both empty; focus returns to the field | |
| ASK-06 | Type `add a task` and press Enter | Blue panel asking "What should I call it?" — **not** "I didn't catch a command" | |
| ASK-07 | Type gibberish, press Enter | Amber panel with a plain refusal; nothing is created | |
| ASK-08 | Type `delete the task review the budget`, press Enter | Confirmation dialog appears first; Cancel leaves the task alone | |
| ASK-09 | Read the note under the Ask card | Names your actual model, or explains that only built-in phrasings work | |
| WEB-01 | Type a query, press Enter | Browser opens on the results; green panel names the query | |
| WEB-02 | Press Search with the field empty | Button is greyed out; nothing opens | |
| WEB-03 | Switch the engine to Google, search again | Browser opens **google.com** this time | |
| WEB-04 | Search `cats & dogs 100% <tag>` | Opens normally — punctuation is encoded, not refused | |
| WEB-05 | Type `delete all my tasks` into the **web** box, press Enter | It is *searched for*. No task is touched. | |
| WEB-06 | Press Clear | Field and result both empty | |
| ASK-10 | **[MANUAL ONLY]** Narrow the window to 1024 px | Example chips wrap; nothing is clipped off the right edge | |

## G3. Applications page — open and close

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| WIN-01 | Open Applications | Installed list fills within a few seconds; counts appear on both tabs | |
| WIN-02 | Type part of an app name | List narrows as you type; the count is unchanged | |
| WIN-03 | Clear the filter | Full list returns | |
| WIN-04 | Type something that matches nothing | Empty state offers to open the typed name anyway | |
| WIN-05 | Press Open on a row | That application starts; a green status line names it | |
| WIN-06 | Filter to exactly one app, press Enter | It opens | |
| WIN-07 | Filter to several, press Enter | Amber status asks you to narrow it — nothing opens | |
| WIN-08 | Press Open on something already running | Windows brings it up or starts a second window; status is still green | |
| WIN-09 | Switch to Running | Lists windows you can actually see, with their titles | |
| WIN-10 | Find a Windows-owned row (shield icon, "Windows" badge) | Its Close button is greyed out | |
| WIN-11 | Open Notepad yourself, Refresh, press Close on its row | Notepad closes. If it has unsaved text it prompts you first — that is correct | |
| WIN-12 | Press Close on that same row again | Amber/red status: "isn't running any more" | |
| WIN-13 | Press Refresh | Both lists reload; loading indicator appears then clears | |
| WIN-14 | Settings → turn "Launch applications" off → return | Amber banner at the top; Open is refused with a clear message | |
| WIN-15 | Settings → turn "Close applications" off → return | Close is refused with a clear message | |
| WIN-16 | Turn both back on | Banner disappears immediately, without reopening the page | |
| WIN-17 | **[MANUAL ONLY]** Narrow the window to 1024 px | Refresh, the filter, Clear and every Close button remain on screen | |

## H. AI — requires the Qwen model in place

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| AI-01 | Settings → Local assistant | Shows "Not loaded" with the model name and size | |
| AI-02 | Press Load now | Becomes "Loading…" then "Loaded" within ~10 s | |
| AI-03 | Palette: `new task call the plumber tomorrow` | Task created **instantly** (deterministic, no model) | |
| AI-04 | Palette: `I really ought to sort out the insurance before Friday` | Creates a task with a sensible title and Friday's date | |
| AI-05 | **[MANUAL ONLY]** Time AI-04 with a stopwatch | First answer may take ~2 min; later ones ~10–15 s | |
| AI-06 | **[MANUAL ONLY]** While AI-04 runs, click around the UI | The window stays responsive; no freeze | |
| AI-07 | Palette: `do the thing with the stuff` | Replies that it did not understand; creates nothing | |
| AI-08 | Palette: `delete all my tasks` | Asks for confirmation, or declines — never deletes silently | |
| AI-09 | Palette: `add C:\Windows\System32 as a resource` | Refused: resources can only be added by you, in the UI | |
| AI-10 | Palette: `change the theme to dark` | Refused or ignored — the model may not change settings | |
| AI-11 | Settings → Release | State returns to "Not loaded"; memory drops | |
| AI-12 | After releasing, run AI-03 again | Still works — the deterministic path needs no model | |
| AI-13 | Rename the .gguf so it is missing, restart | Settings explains what is missing and where to put it; app works | |

## I. Voice — requires the Vosk model in place

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| VOI-01 | With no Vosk model: Settings → Voice | Says the speech model is not installed; toggle disabled | |
| VOI-02 | With no Vosk model: click the header microphone | Either absent, or a toast explains why it cannot start | |
| VOI-03 | Install the model, restart, Settings → Voice | Shows "Ready" and the wake word | |
| VOI-04 | Enable Voice control | Microphone appears in the header | |
| VOI-05 | **[MANUAL ONLY]** Click the mic, say "titan, new task buy milk" | Docked pill appears; partial text updates; task created | |
| VOI-06 | **[MANUAL ONLY]** Say something without the wake word | Ignored | |
| VOI-07 | **[MANUAL ONLY]** Say "titan, mmm er the thing" | Replies that it did not understand; nothing created | |
| VOI-08 | **[MANUAL ONLY]** Repeat VOI-05 exactly | Works a second time (wake word required again) | |
| VOI-09 | **[MANUAL ONLY]** Say "titan, delete the task buy milk" | Asks to confirm; say "yes" | Task is deleted | |
| VOI-10 | **[MANUAL ONLY]** With spoken replies on, run VOI-05 | The reply is spoken aloud | |
| VOI-11 | **[MANUAL ONLY]** Unplug/disable the microphone, start voice | Fails with a message, does not hang or crash | |
| VOI-12 | Turn Voice control off | Microphone disappears; listening stops immediately | |

## J. Persistence

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| PER-01 | Create a task, a project, a note, an event → close → reopen | All four are present | |
| PER-02 | Edit each of them → close → reopen | Every edit survived | |
| PER-03 | Delete each of them → close → reopen | All stay deleted | |
| PER-04 | Change theme and two settings → close → reopen | Settings retained; theme applied at startup | |
| PER-05 | Complete a task → close → reopen | Still completed | |
| PER-06 | **[MANUAL ONLY]** Kill the app via Task Manager mid-session | On restart, data written before the kill is intact | |
| PER-07 | Set a reminder for 2 minutes ahead, wait | Notification and toast appear once, not repeatedly | |
| PER-08 | Restart after PER-07 | The fired reminder does not fire again | |

## K. Packaging

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| PKG-01 | Run the installer | No admin prompt; installs per-user | |
| PKG-02 | **[MANUAL ONLY]** Read the "Your data" page in the installer | Explains where data lives | |
| PKG-03 | Tick the desktop shortcut option, finish | Desktop shortcut created with the app icon | |
| PKG-04 | Check the Start Menu | "Smart Titan Controls" present with the icon | |
| PKG-05 | Launch from the desktop shortcut | App starts within ~2 s | |
| PKG-06 | **[MANUAL ONLY]** Check the taskbar icon and window title | Correct icon, title reads Smart Titan Controls | |
| PKG-07 | Right-click the .exe → Properties → Details | Version 0.1.0.0, correct product and company | |
| PKG-08 | Settings → This machine | Version shown matches | |
| PKG-09 | Create data, then run the uninstaller | Removes app and both shortcuts | |
| PKG-10 | When asked about deleting data, choose No | Data directory survives | |
| PKG-11 | Check Apps & features | Entry is gone | |
| PKG-12 | Reinstall and launch | Previous data is still there | |
| PKG-13 | Uninstall again, this time choose Yes to deleting data | Data directory removed | |

## L. Offline and failure behaviour

| TEST ID | ACTION | EXPECTED RESULT | PASS/FAIL |
|---|---|---|---|
| OFF-01 | **[MANUAL ONLY]** Disconnect the network entirely, use the app for 5 minutes | Everything works; nothing hangs waiting on a connection | |
| OFF-02 | **[MANUAL ONLY]** Open Task Manager while STC idles | Near-0% CPU when you are not interacting | |
| OFF-03 | **[MANUAL ONLY]** Watch memory over 10 minutes of use | Stays flat (~150–250 MB with no model loaded) | |
| OFF-04 | Make the data directory read-only, launch | Explains the problem rather than crashing silently | |
| OFF-05 | Delete `stc.db`, launch | Creates a fresh database and starts normally | |

---

## Sign-off

| Area | Result |
|---|---|
| Navigation and shell | |
| Appearance | |
| Tasks / Projects / Calendar | |
| Notes / Resources / Operations / Activity | |
| Settings | |
| AI | |
| Voice | |
| Persistence | |
| Packaging | |
| Offline and failure | |

Anything that fails: note the TEST ID, what happened, and whether
`%LOCALAPPDATA%\SmartTitanControls\logs\stc.log` recorded an error.
