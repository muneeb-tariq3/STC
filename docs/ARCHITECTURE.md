# STC Architecture

Smart Titan Controls is a **native Windows desktop application**. PySide6 + Qt
Quick/QML for the interface, a pure-Python application core, SQLite for
persistence, and a local Qwen3-4B model for language understanding.

Everything runs on the user's machine. There is no server, no cloud service,
and no network dependency at runtime.

---

## 1. Layers

Dependencies point **downward only**. A module may import from layers below it
and never from layers above.

```
                    ┌─────────────────────────┐
                    │        QML UI           │  ui/
                    │  presentation only      │
                    └───────────┬─────────────┘
                                │  context properties, signals, slots
                    ┌───────────▼─────────────┐
                    │   Bridge (PySide6)      │  stc/bridge/
                    │  QObject controllers    │
                    └───────────┬─────────────┘
                                │
          ┌─────────────────────▼──────────────────────┐
          │                Services                     │  stc/services/
          │  business logic, validation, orchestration  │
          └──┬───────────┬──────────┬──────────┬────────┘
             │           │          │          │
   ┌─────────▼──┐  ┌─────▼────┐  ┌──▼──────┐ ┌─▼──────────┐
   │Repositories│  │ Commands │  │ winint  │ │intelligence│
   │            │  │ pipeline │  │ Windows │ │  + voice   │
   └─────┬──────┘  └──────────┘  └─────────┘ └────────────┘
         │
   ┌─────▼──────┐
   │  db (SQLite)│  stc/db/
   └─────────────┘

              stc/core/  — imported by everything, imports nothing
```

### Hard rules

| Rule | Enforced by |
|---|---|
| QML contains no business logic | Bridges expose only data + slots |
| QML contains no SQL | Only `stc/repositories/` may import `stc.db` |
| No ad-hoc SQL anywhere | Every query lives in a repository method |
| The model never executes anything | `stc.intelligence` returns an `Intent` and nothing else |
| Every command is validated | `ValidatedIntent` is a distinct type handlers require |
| `stc.core` imports no other STC layer | Would create a cycle |
| Services never import Qt | The core must be testable headless — and is (55 tests, no UI) |

---

## 2. Application lifecycle

Composition happens in exactly one place: `stc/app.py`.

### Startup

| # | Step | Why here |
|---|---|---|
| 1 | Resolve paths | Everything else needs writable directories |
| 2 | Load config | `settings.json` + `STC_*` environment overlay |
| 3 | Configure logging | Before anything that could fail interestingly |
| 4 | Create `QGuiApplication` | Required before any `QObject` exists |
| 5 | Open database, migrate | Services need a current schema |
| 6 | Register services (lazy) | Factories only — **nothing is constructed** |
| 7 | Build command pipeline | Then `verify_coverage()` fails fast on a gap |
| 8 | Build bridges | Expose as QML context properties |
| 9 | Load QML | `ui/Main.qml`; missing root object is fatal |
| 10 | Ready | Publish `APP_READY`, start the 30 s housekeeping timer |

Deferred to 2 s after first paint: activity-log pruning, the once-a-day
automatic backup, and a first reminder sweep. **The SLM is not preloaded** — it
loads on the first command the deterministic resolver cannot handle, and not
before.

Step 6 also **pushes the persisted settings into the runtime configuration**,
and subscribes to `SETTING_CHANGED` to keep doing so. The two halves are easy to
mistake for one: the SQLite `settings` table is the user's durable choice, while
the `AppConfig` dataclasses are what the services actually read and are rebuilt
from machine defaults on every launch. Without that bridge, switching voice on
in Settings would persist perfectly and change nothing. `Application.
_RUNTIME_SETTINGS` is the map, and `tests/test_integration.py` checks that every
entry names a real setting *and* a real config field of the same type.

Turning a subsystem off also stops it there and then — disabling voice releases
the microphone, disabling the assistant unloads the model — rather than merely
forbidding the next start.

### The housekeeping tick (30 s)

Deliberately slow, and tolerant of failure at every step:

| Step | Does | On failure |
|---|---|---|
| Reminders | Announces due calendar reminders and today's tasks, on the IO pool | Logged; next tick retries |
| Model idle check | Only if a model was ever built | Logged |
| Resource evaluation | Recomputes the pressure mode, publishes on change | Logged |

A calendar reminder is consumed by clearing its `reminder_at`, so a restart
cannot replay it; task announcements are tracked in memory per day, so they
reset at midnight rather than growing without bound.

### Shutdown

Idempotent, and reachable from the window closing, `aboutToQuit`, or a startup
exception:

1. Stop the housekeeping timer.
2. **Destroy the QML engine and drop the bridges.** QML bindings re-evaluate
   during window destruction; releasing bridges first produces a null-property
   error for every binding in the app.
3. Shut down producers (voice, then intelligence).
4. Stop the worker pools.
5. Checkpoint the WAL, close the database.

---

## 3. Threading

| Thread | Runs |
|---|---|
| UI (main) | Qt event loop, all QObject state, all QML |
| `stc-io` (4) | Repository reads, exports, the Start Menu scan |
| `stc-heavy` (1) | Model loading and inference — **serialised** |

`stc-heavy` has exactly one worker on purpose: two concurrent 4-billion-parameter
passes on an 8 GB machine is an out-of-memory kill.

Crossing back to the UI thread goes through `BridgeObject.post()`, which uses a
zero-delay `QTimer.singleShot` bound to the bridge. Event-bus callbacks may
arrive on any thread, so **every** bridge event handler posts before emitting.

SQLite connections are thread-local (`sqlite3` forbids sharing). Writes are
serialised process-wide by a lock; WAL lets readers proceed concurrently.

---

## 4. Service boundaries

| Service | Owns | Never does |
|---|---|---|
| `SettingsService` | The settings registry; validates every write | Accept an unregistered key |
| `ProjectService` | Project rules, name uniqueness, progress aggregate | Touch tasks directly |
| `TaskService` | Task rules, status transitions, project resolution | Recompute progress itself |
| `ScheduleService` | Calendar entries, task time-blocking | Edit task fields other than due date |
| `NoteService` / `ResourceService` | Their entities | — |
| `SearchService` | Cross-entity palette search | Write anything |
| `ActivityService` | The audit trail | Raise into callers |
| `NotificationService` | Transient in-memory notifications | Persist to SQLite |
| `ReminderService` | Turning due dates into notifications | Invent a nudge the user didn't schedule |
| `SystemService` | **The only door to Windows** | Accept an unresolved target |
| `IntelligenceService` | Model lifecycle + interpretation | Execute, or expose a tool API |
| `VoiceService` | Microphone, transcripts, TTS | Interpret meaning |
| `BackupService` | Backup/restore, import/export | Overwrite rows on import |

Services communicate outward through the **event bus**, never by importing the
bridge. That is what lets the UI stay current whether a change came from a
click, a voice command, or a scheduled reminder.

---

## 5. Directory map

| Directory | Responsibility |
|---|---|
| `stc/core/` | Config, paths, logging, errors, result envelope, event bus, DI container, worker pools |
| `stc/models/` | Domain entities — plain dataclasses, no persistence, no Qt |
| `stc/db/` | SQLite connection + forward-only migrations |
| `stc/repositories/` | **All SQL.** One repository per table |
| `stc/services/` | Business logic and orchestration |
| `stc/commands/` | Vocabulary, intent, normalizer, resolver, validator, dispatcher, handlers, router |
| `stc/intelligence/` | Qwen3-4B runtime, model registry/manager, prompts, output schema, response composer |
| `stc/voice/` | Offline recognition (Vosk) and speech output (SAPI5) |
| `stc/winint/` | Windows integration — launcher, processes, app index, platform checks |
| `stc/runtime/` | Resource monitoring and the adaptive policy |
| `stc/bridge/` | PySide6 `QObject`s exposed to QML — **the only Qt outside `ui/`** |
| `ui/` | QML: `Main.qml`, `Stc/Theme`, `Stc/Components`, `Stc/Pages` |
| `assets/` | Fonts and icons (optional at runtime) |
| `models/` | Local model weights — git-ignored, fetched explicitly |
| `docs/` | This documentation |
| `scripts/` | `fetch_model.py` — the only thing that touches the network |
| `tests/` | Headless tests of the whole core |
| `packaging/` | Build configuration |
| `design/` | **The supplied design. Source of truth. Never edited.** |

Two directories are deliberately *not* separated: there is no `managers/`
distinct from `services/`, and no `interfaces/` package. A folder that would
only ever hold one file per sibling is structure for its own sake.

---

## 6. Command architecture

See [COMMAND_ARCHITECTURE.md](COMMAND_ARCHITECTURE.md). In summary:

```
input → normalize → deterministic resolver → [SLM only if it abstains]
      → validator → dispatcher → handler → service → CommandResult → QML
```

The vocabulary is **closed** (`stc/commands/vocabulary.py`). An action outside
it cannot be constructed, so it cannot be dispatched.

---

## 7. Data architecture

See [DATABASE.md](DATABASE.md). Eight tables plus `schema_migrations`:
`settings`, `projects`, `tasks`, `events`, `resources`, `notes`, `activity`,
`command_history`.

---

## 8. Error handling

Every deliberate failure derives from `StcError` and carries two texts:

* `user_message` — the **only** thing shown in the UI. Plain, no jargon.
* `detail` — goes to the log and nowhere else.

The dispatcher converts exceptions into a `CommandResult`, so QML sees one
shape for success, refusal and failure alike. An unexpected exception is logged
with a traceback and reported as "Something went wrong on my side" — internal
detail never reaches the screen.

`@guarded` on bridge slots stops any exception crossing back into the QML
engine, where it would be either swallowed or fatal depending on the build.

---

## 9. Resource management

See [RESOURCE_MANAGEMENT.md](RESOURCE_MANAGEMENT.md).

The application itself is negligible; the model is the entire cost. The policy
degrades in stages — shrink context, then refuse new loads, then unload — and
STC remains fully usable at every stage because the deterministic path needs no
model at all.

---

## 10. Forbidden

Never introduce: React, Tauri, Electron, Flask, Django, FastAPI, REST APIs, a
cloud backend, Firebase, Supabase, paid APIs, cloud AI, or remote inference.

Never: put business logic or SQL in QML, bypass the validator, let the model
execute an action, or ship a `shell=True` call.
