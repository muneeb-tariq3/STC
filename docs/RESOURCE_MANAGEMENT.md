# Resource Management

STC targets machines where 8 GB of RAM is the whole budget and there is no
dedicated GPU. The application's baseline is fixed and modest; **the model is
the entire variable cost**, and this is how that cost is kept under control.

---

## 1. Budget

**Measured** on the development machine (Python 3.12, PySide6 6.11, 1440×900
window, model installed but not loaded):

| Stage | Resident set |
|---|---|
| After startup, before first paint | **90 MB** |
| Idle, window painted | **147 MB** |
| Idle, +3 s (steady state) | **148 MB** |
| Idle, offscreen backend (no scene graph) | **73 MB** / 83 MB after warm-up |
| Qwen3-4B Q4_K_M @ 8K, when loaded | **+~5.3 GB (measured)** |
| Qwen3-4B Q4_K_M @ 2K, when loaded | +~4.4 GB (measured) |
| Vosk small English, when listening | +~50 MB |

> **Corrected after measurement.** The 2.9 GB figure for a loaded model was an
> estimate, and it was wrong by 2.5 GB: a real 8K load peaks at 5387 MB. The
> load gate (`required_free_ram_mb`) was raised from 3400 to 5400 to match, so
> an 8 GB machine now degrades to a 2K context or refuses the load, instead of
> being green-lit into swap. `tests/test_intelligence.py` pins the estimate to
> the measurement so the two cannot drift apart again.

The offscreen row is the same application with the GPU scene graph absent. It
is listed because it separates the two costs cleanly: ~73 MB is Python, Qt and
the QML engine; the remaining ~65 MB is the rendered scene. Only the second
scales with window size.

### Startup

| | |
|---|---|
| Packaged `.exe`, process start to interactive | **~1.1 s** (80 MB resident) |
| From source, warm start | **~0.87 s** |
| From source, first launch after boot | ~3.4 s |

Warm is the case that matters, and it is comfortably inside the 2-second budget.
The gap between the two is almost entirely the operating system paging in Qt's
DLLs — of the 3.4 s, ~2.6 s is `import PySide6` plus `import stc.app`, against
~0.6 s warm. Nothing in STC's own composition is slow: database and migrations
~5–40 ms, services and pipeline ~2 ms, the QML shell ~175 ms warm.

That also means the biggest available startup win is **not** in this codebase —
it is shipping a packaged build, where the interpreter and the DLL set are
fixed and the OS file cache does the rest.

> **Correction to the original brief.** The brief cited 10–15 MB idle (20 MB
> with the voice overlay) from the previous build. **That figure is not
> attainable on PySide6 + Qt Quick and should not be treated as a target.** The
> QML engine, the scene graph and the Python runtime cost roughly 90 MB before
> a single pixel is drawn, and the GPU-backed scene adds ~55 MB more. The old
> number presumably measured a different process boundary — a Tauri build puts
> the UI in a separate WebView process, so the Python side alone can look tiny.
>
> This is a cost of the mandated stack, not of the implementation, and it does
> not threaten the 8 GB target: 148 MB is 1.8% of 8 GB. What matters is the
> *variable* cost, and that is entirely the model.

The real constraint, which **is** met: STC adds nothing beyond that baseline
until a feature is used, and the model — the only allocation that could
actually strain an 8 GB machine — is not resident until it is needed.

Verified: with the weights installed on disk, a session that issues only
deterministic commands reports `model_state=absent` and never allocates the
5.3 GB.

---

## 2. Lazy construction

`ServiceContainer` registers **factories**, not instances. At startup nothing
is constructed except what the first frame requires. The AI manager, the voice
engine, and the Windows application index are built on first use — for many
sessions, never.

Concretely:

* the SLM is not preloaded, and loads only when the deterministic resolver
  abstains;
* `VoiceEngine` is constructed on the first `start()`, not at launch;
* the Start Menu scan runs on the first `OPEN_APPLICATION`, then caches to disk
  for 24 hours;
* pages are `Loader`-backed, so a session that never opens the calendar never
  pays for it;
* `Application.shutdown()` only wakes subsystems that were actually built —
  `container.is_constructed(...)` is checked first.

---

## 3. Monitoring

`ResourceMonitor` samples RAM and CPU via `psutil`, cached for 2 seconds and
polled by the 30-second housekeeping timer. Slow on purpose: a monitor that
burns CPU on a low-end laptop defeats itself. Nothing allocates per sample.

`psutil.cpu_percent(interval=None)` is used — the blocking form would stall the
caller.

---

## 4. Modes

`ResourcePolicy` classifies each sample:

| Mode | Trigger | Effect |
|---|---|---|
| `NORMAL` | > 1200 MB free, CPU < 85% | Full 8K context |
| `DEGRADED` | ≤ 1200 MB free **or** CPU ≥ 85% | Context halved to 4K; inference limited to 1 thread; new loads discouraged |
| `CRITICAL` | ≤ 600 MB free | **Model unloaded immediately**; new loads refused |
| `UNKNOWN` | `psutil` unavailable | Conservative: minimum context |

Degradation is **staged**: shrink context, then refuse new loads, then unload.
STC never lets the machine start swapping — on a modest SSD that is
indistinguishable from a hang.

**At every stage STC remains fully usable.** The deterministic resolver needs
no model at all, so `CRITICAL` costs natural-language interpretation, not the
application.

---

## 5. Load decisions

`ResourcePolicy.may_load_model()` returns allow/deny plus a context size and a
plain-language reason:

* free RAM ≥ 5400 MB and `NORMAL` → allow at 8K;
* `DEGRADED` → allow at 4K;
* free RAM between 4590 and 5400 MB → allow at 2K. The KV cache scales with
  context, not the weights, so a smaller context genuinely helps;
* below that → refuse, with the numbers in the message: *"I need about 5400 MB
  free and there's 1900 MB."*

Both thresholds are measured rather than chosen: a real 8K load peaks at
5387 MB and a 2K load at 4519 MB, which is 84% of it — hence
`REDUCED_CONTEXT_RATIO = 0.85`.

---

## 6. Unloading

Two independent triggers, checked every 30 s:

1. **Idle** — 5 minutes without a generation (configurable 30–3600 s).
2. **Memory pressure** — `CRITICAL` unloads immediately.

The second matters more: it is what stops STC being the reason another
application fails to allocate.

---

## 7. Threading and inference

| Pool | Workers | Runs |
|---|---|---|
| `stc-io` | 4 | Repository reads, exports, Start Menu scan |
| `stc-heavy` | **1** | Model loading and inference |

One heavy worker is a hard limit: two concurrent 4B passes on an 8 GB machine
is an out-of-memory kill.

Inference threads = physical cores, dropping to 1 under `DEGRADED`. A core is
reserved for the rest of the system only on quad-core machines and above.

That rule was the other way round until it was measured. On the 2-core
baseline, reserving a core cost 35% of every answer (16.0 s against 11.9 s
steady-state) to protect a UI thread that is idle waiting for exactly that
answer. `DEGRADED` still forces a single thread, which is the case the reserve
was really for.

**Inference is never continuous.** There is no background loop, no speculative
generation, no idle "warm-up" pass.

---

## 8. UI cost

The UI is the other place a low-end machine can be lost, so:

* **Reduced motion is enabled automatically at ≤ 8 GB RAM.** It only ever turns
  motion *on*-to-*off*; a user who deliberately disabled it is not overridden
  on the next launch.
* Reduced motion sets every duration to 0 **and** disables drop shadows
  (`Theme.effectsEnabled`), replacing them with hairline borders. Blurred
  shadows per card are the single most expensive thing the design asks for.
* Backdrop blur is used **once** (the command palette), never per-panel.
* No always-running timers. The only periodic timer in the application is the
  30-second housekeeping tick.
* Animations bind their `running` to visibility, so nothing animates off-screen.
* The UI refreshes on **events**, not polling — services publish, bridges
  re-emit.
* Pages load asynchronously and are released when left.

---

## 9. Storage

* SQLite in WAL mode; checkpointed on shutdown and before every backup.
* `activity` is the only unbounded table — pruned to 180 days (configurable
  7–3650) shortly after startup, off the UI thread.
* Backups are capped at 10, oldest pruned.
* The Start Menu index is cached to disk and refreshed at most daily.

---

## 10. Verifying the budget

```python
App.resourceStatus()   # totalRamMb, availableRamMb, cpuPercent,
                       # processRamMb, physicalCores, mode
App.aiStatus()         # state, contextTokens, estimatedRamMb, installed
```

Both are surfaced on the Settings page. `processRamMb` is STC's own resident
set. The number to watch is its *change* over a session, not its absolute
value: a steady ~148 MB with the model absent is correct; growth without a
model load means a leak.
