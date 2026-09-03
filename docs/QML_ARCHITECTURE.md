# QML Architecture

How the supplied design maps onto reusable QML, and where the line between QML
and Python sits.

---

## 1. Module layout

```
ui/
├── Main.qml                  the shell: window, routing, bridge wiring
└── Stc/
    ├── Theme/     (module Stc.Theme)       Tokens, Theme — both singletons
    ├── Components/(module Stc.Components)  34 reusable components
    └── Pages/     (module Stc.Pages)       one file per page
```

All thirteen pages are built: Dashboard, Assistant, Tasks, Projects, Calendar,
Operations, Applications, Resources, Notes, Activity, Notifications, Search and
Settings. `PlaceholderPage` remains as the frame for anything added later;
nothing uses it now.

Two of them sit directly on top of subsystems rather than on stored data:

* **Assistant** — the AI input and the web-search input, side by side and
  deliberately not the same control. The AI box runs the full pipeline
  (rules first, model only when they abstain) and badges which route answered;
  the web box issues `WEB_SEARCH` directly, so a query that reads like an
  instruction is searched for rather than obeyed.
* **Applications** — the installed list from the Start Menu index and the
  running list from the window enumeration, each with the action that makes
  sense for it. See [WINDOWS_INTEGRATION.md](WINDOWS_INTEGRATION.md) §5.

Adding a page means four registrations, and missing any one fails differently:
`PAGES` in `navigation_bridge.py` (otherwise nothing can reach it), the
`pageSources` map in `Main.qml` (otherwise the Loader stays blank), `qmldir`
(otherwise the module import fails), and the file itself.
`test_assistant_and_applications.py` asserts all four for every page.

Each directory carries a `qmldir`; `ui/` is added to the engine's import path,
so components are used by name (`import Stc.Components`) rather than by
relative file path. Moving a file does not break its call sites.

---

## 2. The UI / Python boundary

| QML owns | Python owns |
|---|---|
| Presentation and layout | Data and business logic |
| Animation and transitions | Persistence |
| Visual state (hover, press, focus, open/closed) | Application state (current page, settings, model state) |
| User interaction | Commands and validation |
| Which component renders what | What is allowed to happen |

QML contains **no** business logic and **no** database access. If a QML file is
deciding whether something is permitted, that decision is in the wrong place.

### The bridge

Seven `QObject`s, exposed as context properties:

| Name | Purpose |
|---|---|
| `App` | Identity, settings, AI/voice/system status, model and voice actions |
| `Nav` | Current page, page catalogue, navigation history |
| `ThemeCtl` | Theme choice, reduced motion, density |
| `Commands` | **The only mutation path.** Submit text/voice/UI commands |
| `Data` | Read access: tasks, projects, events, notes, activity, search, summary |
| `Notifications` | Notification list, unread count, toasts |
| `Chat` | **Conversation only.** Send a message, read the transcript |

> Named `ThemeCtl`, not `Theme`: `Theme` is the QML design-token singleton, and
> a context property of the same name would shadow it throughout the UI.

**Reads** go through `Data`. **Writes** go through `Commands` — so every
mutation, whether from a button or a spoken sentence, is validated once, logged
to activity once, and recorded in command history once. There is no privileged
UI path.

`Chat` is the exception that proves it: a seventh bridge rather than a mode of
`Commands`, precisely so that the Chatbot page has no route to the dispatcher
at all. Nothing on that bridge constructs an `Intent`, and
`tests/test_architecture.py` fails the build if it starts to. When a chat
message turns out to be an instruction, the reply carries a *suggestion* and
the page offers a button that navigates to the Assistant with the words in the
box, unsent. See `CHATBOT.md`.

### Threading

`CommandBridge.submit()` hands the router to a worker thread and returns
immediately. Running it on the UI thread would freeze the window for the length
of an SLM inference — seconds on a 6th-generation i5. This is the single most
important threading decision in the application.

Results marshal back via `BridgeObject.post()`. Event-bus callbacks may arrive
on any thread, so **every** bridge event handler posts before emitting a signal.

`@guarded` on slots stops exceptions crossing back into the QML engine, where
they would be either swallowed or fatal depending on the build.

---

## 3. Data flow

```
service changes data
   → EventBus.publish(TASK_CHANGED)
   → DataBridge._on_task_changed  (may be on a worker thread)
   → post(...)                    (hop to the UI thread)
   → tasksChanged signal
   → QML re-reads Data.tasks()
```

The UI refreshes on **events, not polling**. Nothing in the QML layer runs a
timer to check whether data changed.

`Data` returns plain lists of dicts, which is adequate for STC's collection
sizes and keeps the boundary obvious. Measured against a deliberately oversized
database — 2,000 tasks, 120 projects, 400 notes, 300 resources — the full task
read is ~10 ms and a palette search ~2 ms, so the simple shape is not the
bottleneck. When a list does grow large enough that rebuilding it per change is
visible, the migration path is per-entity `QAbstractListModel` subclasses in
`stc/bridge/` — the QML call sites do not change, because they already bind to
a model property.

Read slots declare a **safe default**: `@guarded(default=[])` on the list slots,
`default={}` on the mappings. QML binds `Data.tasks().length`, and handing it
`undefined` after a failed read turns a recoverable database error into a
broken page. An empty list renders an empty page, which is honest and
survivable.

### Values coming *in* from QML must be unwrapped

A JavaScript object literal — `Commands.runAction("CREATE_TASK", { title: "…" })`
— does **not** reliably arrive as a Python `dict`. On PySide6 6.11 it arrives as
a `QJSValue` wrapper, which fails every `**kwargs` expansion and every `.get()`
on the Python side.

This is not theoretical: it silently broke *every* button in the application
that carried data. The slot raised inside `@guarded`, the traceback went to the
log, and the button did nothing at all — no row, no toast, no clue.

Every slot that accepts a `QVariant` from QML therefore passes it through
`BridgeObject.from_qml()` first (`CommandBridge.runAction`,
`NavigationBridge.navigate`, `AppBridge.setSetting`). It unwraps recursively and
is detected by duck-typing `toVariant()` rather than importing `QJSValue`, so
the bridge base keeps no dependency on the QML engine.
`tests/test_regression.py` drives a real QML object literal through the pipeline
to a database row, which is the only way this stays fixed.

---

## 4. Components

**Primitives and shell (22):** `Surface` `StcText` `Icon` `StcButton`
`IconButton` `StcTextField` `Badge` `Divider` `ProgressBar` `Card` `StatCard`
`SectionHeader` `EmptyState` `LoadingState` `Toast` `NavigationItem` `Sidebar`
`Header` `SearchBar` `CommandPalette` `VoiceOverlay` `PageScaffold`.

**Forms (7):** `FormDialog` `FormField` `FormTextArea` `FormSelect`
`FormDateField` `ConfirmDialog` `SegmentedControl`, plus `Toggle` and
`SettingRow` for the Settings page.

**Entity views (5):** `TaskRow` `ProjectCard` `EventRow` `NoteCard`
`ResourceRow` `ActivityRow`. Each was built with its page, from real data,
rather than designed against an imagined shape.

Full API in [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) §8.

Deliberately **not** built, to avoid structure for its own sake:

* a generic `Modal` — `Dialog` + `Surface` covers it in five lines;
* a generic `Table` — only the Operations Center has one, and it is laid out
  inline there from `RowLayout` + `Divider`. One caller does not justify a
  component with a column-definition API;
* a `Tooltip` — Qt Quick Controls provides one.

### Traps that have each cost a debugging session

* **A property named `onFoo` is parsed as a signal handler** and breaks the
  file. This bit the Material `on-*` colour roles once.
* **Redeclaring an `Item` property shadows the base member.** A `property bool
  enabled` on a component looks harmless and silently stops `enabled` from
  propagating to children, so a "disabled" control keeps taking clicks.
* **A `Flow` in a layout must say `Layout.preferredWidth: 0`.** A Flow reports
  its contents *unwrapped* as `implicitWidth`, so the layout adopts that as the
  width it wants: instead of wrapping, the flow pushes the whole content column
  wider than the window and the page's own buttons go off the right edge.
* **A fixed `Layout.preferredWidth` needs a `Layout.minimumWidth` beside it**
  if the row is wide. Same symptom, different cause, and both only appear at
  the 1024px minimum window — which is why the check below renders each page
  at that size and compares against the available width.

`tests/test_architecture.py` fails the build on the first two;
`tests/test_assistant_and_applications.py` on the third. The width overflow is
caught by rendering, not statically — see §8.

### Composition rules

Every component is configurable through properties and communicates upward
through signals. A component never reaches for a bridge — except pages, which
are the composition layer and legitimately bind to `Data` and `Commands`.

`Surface` is the base for anything with elevation. `PageScaffold` frames every
page, which is what keeps the left edge of every heading on the same line as
you move between them.

---

## 5. Routing

`Nav.currentPage` (a Python property) drives a `Loader` in `Main.qml`. Pages
load **asynchronously** and are released when left, so a session that never
opens the calendar never pays for it.

Navigation has exactly one entry point: `Nav.navigate(pageId)`. The sidebar
calls it, `CommandBridge.navigationRequested` is connected to it, and the
palette routes through a `NAVIGATE` command. Unknown page ids are ignored, not
guessed at — a misheard page name fails closed.

One `Loader` means one resident page: assigning `source` destroys the previous
item, so thirteen unvisited pages cost nothing. The Loader also *reports* the
transition — `Nav.pageUnloaded` on `sourceChanged`, `Nav.pageLoaded` when the
new item reaches `Ready` — and Python does the measuring and the logging. The
shell makes no memory decisions itself. See
[RESOURCE_MANAGEMENT.md](RESOURCE_MANAGEMENT.md) §11, including why the load
duration is *not* timed in QML (`sourceChanged` fires after a cached component
has already loaded).

A page must therefore keep nothing that matters in its own properties. Work
that outlives a page goes through `Commands.submitFor(channel, text)` and is
read back with `Commands.jobState(channel)` when the page is rebuilt;
`AssistantPage.restore()` is the worked example.

---

## 6. Interaction specification

| Element | Hover | Press | Focus | Disabled |
|---|---|---|---|---|
| Primary button | fill → `primaryContainer`, 150ms | scale 0.98 | 2px indigo ring | `surfaceHover` fill, `textSubtle` |
| Secondary button | fill → `surfaceHover` | scale 0.98 | 2px indigo ring | as above |
| Icon button | circular `surfaceHover` | scale 0.92 | ring | `textSubtle` |
| Nav item | `surfaceHover` fill | — | ring | — |
| Input | — | — | **2px indigo border** (supplied) | — |
| Palette row | `surfaceHover` fill, scale 0.99 | — | keyboard cursor | — |
| Table row | `surfaceLow` fill | — | — | — |

### Keyboard

| Shortcut | Action |
|---|---|
| `Ctrl+K` / `Ctrl+F` | Open the command palette |
| `Esc` | Close palette or dialog |
| `↑` `↓` | Move through palette results |
| `↵` | Activate result, or run the text as a command |
| `Ctrl+,` | Settings |
| `Alt+←` | Back |

Typing something with no match and pressing `↵` still runs it as a command —
that is how "create a task called X" reaches the pipeline from the keyboard.

---

## 7. Animation specification

Only these animate. Anything not listed does not.

| What | Duration | Easing |
|---|---|---|
| Hover colour | 150ms | InOutQuad |
| Press scale | 120ms | InOutQuad |
| Page fade | 150ms | InOutQuad |
| Palette open (fade + 8px rise) | 150ms | InOutQuad |
| Toast (fade + 12px rise) | 250ms | InOutQuad |
| Progress fill | 250ms | InOutQuad |
| Sidebar collapse | 250ms | InOutQuad |
| Voice pulse (header) | 900ms loop | InOutQuad |
| Voice overlay halo | 900ms loop | InOutQuad |
| Loading dots | 380ms loop | InOutQuad |

All durations come from `Theme.duration*`, which return **0** under reduced
motion. Looping animations bind `running` to visibility, so nothing animates
off-screen. Base easing is `Theme.easing` (`Easing.OutCubic`) for state changes
and entrances; `Theme.easingInOut` (`Easing.InOutQuad`) for symmetric loops.

The redesign adds a small, bounded set: a 110ms text-colour transition on
`StcText`, a 6px page-fade rise on the shell `Loader`, the sliding nav-rail
indicator + its `Theme.glowEnabled` halo, the `SegmentedControl` focus ring,
and (Advanced Mode only) the `LoadingState` scan bar. All honour reduced motion.

Forbidden: parallax, spring/bounce easing, animated gradients, per-frame blur,
anything with `Animation.Infinite` that is not tied to a live state. Glow
(`MultiEffect` with `Theme.glow`) is confined to the nav rail, the brand mark,
focus halos and live pulses — never buttons, cards or list rows.

---

## 8. Responsive behaviour

The design specifies a fixed 280px sidebar and a 1440px content cap. Beyond
that:

| Width | Behaviour |
|---|---|
| ≥ 1440 | Content capped and centred; page margins 32px |
| 1100–1440 | Fluid; 4 stat columns, 2:1 feed/actions split |
| 1024–1100 | 2 stat columns; feed and actions stack |
| < 1024 | **Sidebar collapses to 72px** (icons only); 1 column |
| < 1024 (min) | Window minimum is 1024×640 |

Collapse is automatic below `Theme.layout.compactBreakpoint`, rather than
letting the content area become unusable.

Wide content (tables, the Critical Path timeline) scrolls inside its own
container; the page body never scrolls horizontally.

**This is only ever verified by rendering.** A page that is fine at 1440 can
overflow at 1024 through a single unstated minimum width, and nothing about the
source says so. Both new pages did exactly that on first build — the Assistant
by 191px through an unwrapped `Flow`, the Applications page by 66px through two
fixed `Layout.preferredWidth` values in one row — and the visible symptom was
the *shell's* header button disappearing, not anything on the page. The check
is: load the shell offscreen at 1024×640, walk each page's item tree, and
assert nothing is wider than the page loader.

Two notes for whoever runs that check next:

* `Surface` puts its shadow on a layer when `elevation > 0`, and the offscreen
  platform plugin does not paint layered items — so every card in the
  application grabs blank. Switch reduced motion on first
  (`ThemeCtl.setReducedMotion(true)`); that disables the layer and is what the
  low-end baseline machine renders anyway.
* Settings currently overflows at 1024 by ~40px. Pre-existing, unrelated to the
  two pages above, and not yet fixed.

---

## 9. Accessibility

Implemented: `Accessible.role`/`name` on navigation items, search, and toasts;
full keyboard navigation of the palette; visible 2px focus rings; text at
`body-sm` (14px) minimum, never below 12px; status always paired with a label
or icon, never colour alone; `reducedMotion` honoured throughout; hit targets
at ≥ 36px.

Contrast against the supplied palette: `textOnSurface` `#191c1e` on `#f7f9fb`
is ~15:1, and `textOnSurfaceVariant` `#464555` on the same is ~9:1 — both
comfortably past AA. `textSubtle` (`outline` `#777587`) is ~4.7:1, which passes
AA for normal text but is reserved for genuinely secondary content.

Outstanding: screen-reader labels on the remaining pages as they are built,
a high-contrast variant, and a full tab-order audit.

---

## 10. Performance rules

1. No always-running timers. The application has exactly one periodic timer
   (30 s housekeeping, in Python).
2. Blur is used **once** — the command palette. Never a second blurred surface.
3. Shadows only via `Surface`, and disabled entirely under reduced motion,
   which is automatic at ≤ 8 GB RAM.
4. `clip: true` only where content genuinely overflows; it forces a scissor.
5. Prefer `Rectangle` + `radius` over `MultiEffect`; prefer anchors over
   bindings that recompute per frame.
6. Never bind a property to something that changes every frame.
7. Images must be sized (`sourceSize`), and there are no large bitmap assets.
8. Pages load asynchronously and release when left.
