# Resource Management

STC targets machines where 8 GB of RAM is the whole budget and there is no
dedicated GPU. The application's baseline is fixed and modest; **the model is
the entire variable cost**, and this is how that cost is kept under control.

---

## 1. Budget

**Target: the whole application plus the local AI workload inside 3.0–3.2 GB.**
Measured end-to-end, it lands at **2.06 GB**.

**Measured** on the development machine (Python 3.12, PySide6 6.11, 1440×900
window):

| Stage | Resident set |
|---|---|
| After startup, before first paint | **90 MB** |
| Idle, window painted | **147 MB** |
| Idle, offscreen backend (no scene graph) | **73 MB** |
| VAD listening (no speech) | **+0 MB** — measured over 9 s of audio, no growth |
| Vosk small English, while transcribing | **+134 MB** (released at the end of the utterance) |
| Qwen3-1.7B Q4_K_M @ 1024, loaded | **+~1.93 GB (measured)** |
| **Peak, application + model** | **2061 MB (measured)** |
| After the model is released | **109 MB** |

> **Two corrections after measurement, both in the same direction.**
>
> The 4B model was documented at 5387 MB peak — accurate, and 2.5 GB more than
> the estimate it replaced. Switching to Qwen3-1.7B at a 1024-token window
> brings that to 2003 MB, and the whole application to 2061 MB.
>
> Vosk was documented at "+~50 MB". It is **134 MB** measured. That makes the
> VAD gate in front of it worth considerably more than the original design
> assumed, and it is why the speech model is now loaded on detected speech
> rather than on "start listening".

**The three heavy workloads are sequential, never concurrent.** VAD runs alone
until someone speaks; the speech model loads then and is released when the
utterance ends; and if the command escalates, the audio path is torn down
*before* the language model loads. The peak is therefore the largest single
stage plus the application, not the sum of all three. See
[VOICE.md](VOICE.md) §2.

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
| `NORMAL` | > 1200 MB free, CPU < 85% | Full 1024-token context |
| `DEGRADED` | ≤ 1200 MB free **or** CPU ≥ 85% | Inference limited to 1 thread; new loads discouraged |
| `CRITICAL` | ≤ 600 MB free | **Model unloaded immediately**; new loads refused |
| `UNKNOWN` | `psutil` unavailable | Conservative: loads are gated as if degraded |

**Context is no longer the first lever, and that is a measurement rather than a
preference.** Halving the window from 1024 to 512 saves 58 MB of 2003 — under
3% — and forces the prompt to its lean rendering, which measurably worsens the
answer. `min_context_tokens` therefore equals the ceiling, and the ladder is
threads, then refusal, then unload. See [AI_QWEN.md](AI_QWEN.md) §9.

The 1024-token ceiling itself is not a mode at all: `core.limits.clamp_context`
is the only path to a context size, so no mode, settings file or environment
variable can exceed it.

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
| `stc-io` | **physical cores, clamped to 2–4** | Repository reads, exports, Start Menu scan |
| `stc-heavy` | **1** | Model loading and inference |
| `stc-voice` | 1 (only while listening) | Audio capture and voice activity detection |

The IO pool was a flat 4. On the two-core baseline that is four threads
contending for two cores with the UI thread and the inference worker —
oversubscription that costs context switches and buys nothing, because this
pool's work is short and mostly waiting. It is now sized from **physical**
cores and clamped to 2–4: never fewer than two, so one long read cannot block
everything else, and never more than four, because beyond that the constraint
is the database write lock rather than the queue.

One heavy worker is a hard limit: two concurrent model passes on an 8 GB
machine is an out-of-memory kill.

Inference threads = physical cores, dropping to 1 under `DEGRADED`. A core is
reserved for the rest of the system only on quad-core machines and above.

That rule was the other way round until it was measured. On the 2-core
baseline, reserving a core cost 35% of every answer (16.0 s against 11.9 s
steady-state) to protect a UI thread that is idle waiting for exactly that
answer. `DEGRADED` still forces a single thread, which is the case the reserve
was really for.

**Inference is never continuous.** There is no background loop, no speculative
generation, no idle "warm-up" pass.

**Nothing expensive runs on the UI thread.** Inference and model loading go to
`stc-heavy`; command routing, repository reads, backups and the Start Menu scan
go to `stc-io`; audio capture and voice detection own their own thread. The UI
thread receives finished results through `BridgeObject.post`, which is also why
every event-bus handler in the bridge layer hops threads before touching a
QObject. Restarting the microphone after an inference is queued to a worker for
the same reason — it reopens a device and may reload an acoustic model.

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

Both are surfaced on the Settings page, and together on the **Assistant Usage
& Commands** page, which also shows which of the three stages is currently
holding memory.

`processRamMb` is STC's own resident set. The number to watch is its *change*
over a session, not its absolute value: a steady ~148 MB with the model absent
is correct; growth without a model load means a leak.

The end-to-end figures in §1 were produced by driving the real composition root
— real router, real database, real GGUF — rather than by loading the model in
isolation, because the question this budget answers is what the *application*
costs, not what a model costs.
