# Smart Titan Controls

A native Windows desktop assistant. Projects, tasks, scheduling, notes and
Windows control — driven by clicks, typed commands, or your voice.

Fifteen pages, including **Assistant** (ask in plain words and it happens),
**Chatbot** (talk it through, ask about your own data, or just say what you
want done), **Search** (the web, read and ranked on this machine) and
**Applications** (open a program, or ask a running one to close).

**Most requests never load a model.** A local NLP layer — normalization, typo
tolerance over STC's own vocabulary, exact date parsing and a five-layer intent
resolver — answers commands and data questions in under a millisecond. Only
open-ended conversation reaches the language model.

**Search reads the web without a model.** One Search page with three modes:
Web (fast), Deep (five named sources — Reddit, Stack Overflow, GitHub,
Wikipedia, Super User — grouped into findings) and Titan Controls (your own
data). Pages are read in a headless guest browser with no profile and no
cookies, and every result names its source, its domain and its exact URL. The
ranking is term frequency and TF-IDF, not inference: **no model is involved at
any stage**, and every passage shown is text copied out of the page it names.
See [RESEARCH_SEARCH.md](docs/RESEARCH_SEARCH.md).

**Everything else runs locally too.** SQLite on disk, offline speech
recognition, and two local language models — one that turns a sentence into an
action, one that holds a conversation. Only ever one of them is in memory. No
server, no cloud, no account. The one thing that reaches the network is a
search you asked for.

---

## Stack

Python 3.12+ · PySide6 · Qt Quick / QML · SQLite · Vosk (offline speech) ·
Qwen3-1.7B and DeepSeek-R1-Distill-Qwen-1.5B via llama.cpp (local inference,
one resident at a time)

Not used, by design: React, Tauri, Electron, Flask, Django, FastAPI, REST APIs,
any cloud backend, any paid API.

---

## Run it

```bash
pip install -r requirements.txt
python main.py
```

That is the whole setup. The database is created and migrated on first launch.

### Optional extras

```bash
# Local AI (natural-language commands beyond the built-in patterns)
pip install "llama-cpp-python==0.3.18" \n    --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
python scripts/fetch_model.py            # 2.33 GB, explicit, resumable

# Voice
pip install vosk sounddevice pyttsx3
python scripts/fetch_voice_model.py      # 40 MB speech model
# then enable voice in Settings

# Web and Deep Search (the headless guest browser)
pip install playwright
python -m playwright install chromium    # ~150 MB, one time
```

STC works fully without any of them. Without the model, commands run on the
deterministic path; without Vosk, voice is hidden; without the browser, the
Search page still searches inside Titan Controls and the web modes say what to
install.

### Fonts

Inter and Material Symbols Outlined are bundled in `assets/fonts/` and
registered at startup, so the UI matches the supplied design out of the box.
Both are SIL OFL / Apache-2.0 and redistributable. If they are removed, text
falls back to Segoe UI and icons render as blanks — see
[assets/fonts/README.md](assets/fonts/README.md).

---

## Where things are

| Path | What |
|---|---|
| `main.py` | Entry point |
| `stc/core/` | Config, paths, logging, errors, events, DI, workers |
| `stc/models/` | Domain entities (plain dataclasses) |
| `stc/db/` | SQLite connection + migrations |
| `stc/repositories/` | **All SQL** |
| `stc/services/` | Business logic |
| `stc/commands/` | The command pipeline |
| `stc/intelligence/` | Local Qwen3-1.7B |
| `stc/voice/` | Offline speech |
| `stc/winint/` | Windows integration |
| `stc/runtime/` | Resource monitoring and policy |
| `stc/bridge/` | PySide6 ↔ QML boundary |
| `ui/` | QML |
| `design/` | **The supplied design. Source of truth. Never edited.** |
| `docs/` | Documentation |
| `packaging/` | PyInstaller spec, Windows icon, Inno Setup installer |
| `data/` | Local database, logs, backups (git-ignored) |

---

## Documentation

Read these before changing anything:

| Document | Covers |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, lifecycle, threading, service boundaries |
| [COMMAND_ARCHITECTURE.md](docs/COMMAND_ARCHITECTURE.md) | The pipeline, closed vocabulary, validator |
| [DATABASE.md](docs/DATABASE.md) | Schema, migrations, repositories, backup/import |
| [AI_QWEN.md](docs/AI_QWEN.md) | Model, runtime, lifecycle, structured output |
| [CHATBOT.md](docs/CHATBOT.md) | The Chatbot, the NLP layer, confidence and acting safely |
| [RESEARCH_SEARCH.md](docs/RESEARCH_SEARCH.md) | Web and Deep Search: providers, the five sources, the guest browser, ranking |
| [VOICE.md](docs/VOICE.md) | Speech boundary and privacy |
| [WINDOWS_INTEGRATION.md](docs/WINDOWS_INTEGRATION.md) | What STC can do to your machine |
| [RESOURCE_MANAGEMENT.md](docs/RESOURCE_MANAGEMENT.md) | The 8 GB budget, page lifecycle, model exclusivity |
| [DESIGN_ANALYSIS.md](docs/DESIGN_ANALYSIS.md) | What the supplied design says |
| [DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md) | Tokens and component contract |
| [QML_ARCHITECTURE.md](docs/QML_ARCHITECTURE.md) | UI structure and the Python boundary |

---

## The rules that matter

1. **The command vocabulary is closed.** An action outside `Action` cannot be
   constructed, so it cannot run.
2. **The model never executes anything.** It produces an intent and stops.
3. **Every command is validated** — including ones a button issued.
4. **No business logic or SQL in QML.**
5. **No shell.** `shell=True` appears nowhere.
6. **Nothing downloads by itself.** `scripts/fetch_model.py` and
   `scripts/fetch_voice_model.py` fetch model weights and are never called by
   the application.
7. **The web is reached in exactly one place.** A search you started opens
   pages in a headless guest browser — no profile, no cookies, no logins —
   through `stc/research/browser.py`, and nothing anywhere in STC constructs a
   socket or an HTTP client. Both facts are enforced by
   `tests/test_architecture.py`.
8. **No model touches a search.** Planning, ranking, de-duplication and
   grouping are deterministic local algorithms, and the subsystem cannot import
   the model layer.

---

## Tests

```bash
python -m pytest tests/ -q     # 173 tests

STC_RESEARCH_SMOKE=1 python -m pytest tests/test_research_smoke.py -q -s
```

The second command is opt-in: it opens Chromium and searches the live web.
Everything else runs offline against saved pages.

Headless — the entire application core runs with no UI, which is the point.

| File | Covers |
|---|---|
| `test_architecture.py` | Layering, banned technology, no shell, QML rules |
| `test_command_pipeline.py` | Normalize → resolve → validate → dispatch |
| `test_crud.py` | Manual create/edit/delete for every entity |
| `test_intelligence.py` | Model output parsing and the validator's limits |
| `test_reminders.py` | Reminders, notifications, pinning |
| `test_integration.py` | Settings↔runtime, backup/restore, resource targets |
| `test_regression.py` | CRUD per entity, restart persistence, QML↔Python, Windows safety |
| `test_research_web.py` | Normalisation, provider parsing and fallback, extraction, ranking, cache, budgets |
| `test_research_deep.py` | The five source adapters, grouping, de-duplication, partial failure, cancellation |
| `pages/test_search_page.py` | The Search page in the real shell: modes, results, sources, surviving navigation |
| `test_research_smoke.py` | A real headless search (opt-in) |
| `test_packaging.py` | Frozen-build paths, spec/installer consistency |
| `test_assistant_and_applications.py` | Deterministic-vs-model routing, web-search characters, the UI-only `pid`, app listings |

---

## Build a Windows executable

```powershell
pip install pyinstaller
powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Installer
```

Produces a 273 MB application directory and a per-user installer with Start
Menu and desktop shortcuts, an uninstall entry, and an uninstaller that leaves
your data alone unless you ask it not to. See
[packaging/README.md](packaging/README.md).

The AI and speech **runtimes** are bundled (llama.cpp 9 MB, Vosk 52 MB) —
someone who ran an installer cannot `pip install` an extra, so leaving them
out would make both features permanently unreachable. The **model files** are
not bundled: they are user-supplied and live in
`%LOCALAPPDATA%\SmartTitanControls\models\`, which the Settings page prints.

---

## Hardware

| | Minimum | Recommended |
|---|---|---|
| Desktop | i5 3rd gen+ | i5 6th gen+ |
| Laptop | i5 6th gen+ | i5 8th gen+ |
| RAM | 8 GB | 12 GB |
| Storage | SSD | SSD |
| GPU | not required | not required |

Baseline test machine: i5-6300U, 8 GB DDR4, NVMe SSD, Intel HD 520.

### Measured

Taken on the development machine with a headless (offscreen) render backend, so
treat the memory figure as a floor — a real window with a scene graph on Intel
HD 520 adds to it.

| | Measured |
|---|---|
| Startup, packaged `.exe` | **~1.1 s** to interactive, ~80 MB resident |
| Startup, from source, warm | **~0.87 s** to interactive |
| Startup, from source, first ever launch | ~3.4 s (Qt DLL loading dominates) |
| Resident memory, model unloaded | **~73 MB**, ~83 MB after warm-up |
| Intent recognition (deterministic) | **0.02–0.09 ms** |
| Universal search, per keystroke | **~2 ms** |
| Full task list, 2,000 tasks | ~10 ms |
| Task create (indexes + progress) | ~0.4 ms |

The 2,000-task / 120-project / 400-note database above is deliberately larger
than a real user's; nothing in it approached a visible delay.

The model adds **~5.4 GB when loaded at 8K context** (~4.5 GB at 2K) — measured,
not estimated. It is not loaded until a command the deterministic resolver
cannot handle arrives, so ordinary use never pays for it. Under memory pressure
it loads with a reduced context, then not at all, then unloads; STC stays fully
usable without it.

| Local AI, measured | |
|---|---|
| Model load | ~5–8 s |
| First answer after a load | ~2 min (prompt evaluation) |
| Subsequent answers | **10–16 s** |
| Speech recognition | **0.4× real time**, 1.6 s model load |
