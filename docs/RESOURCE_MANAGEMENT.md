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

`logs/lifecycle.log` is the other half of the answer, and the one that shows
*change* rather than a moment: every page load, every page unload, every model
event and every background job, each with the RSS either side of it. See §11.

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


---

## 11. Page lifecycle, jobs, and the central resource manager

Everything in §§1–10 is about the model, because the model is the large cost.
This section is about the small ones — and, more importantly, about who owns
the decisions.

### One manager, not a dozen

`stc/runtime/resource_manager.py` owns page lifecycle, model lifecycle, memory
level, release policy, background-job tracking and lifecycle logging. Pages and
services do not measure memory and do not decide to release anything; they
report events to the manager and it decides. A page with its own idea of memory
management is how an application ends up with a dozen incompatible ideas of how
much memory it is using.

It imports nothing above `stc.runtime`. The model, the QML engine and the
services it releases are reached through callbacks registered in `stc/app.py`,
so the whole class is testable with no Qt and no model present.

### One page is resident, and that is enforced by construction

`Main.qml` holds a single `Loader`. Assigning `source` destroys the previous
item, so two pages are never in memory at once and a page that is never visited
is never compiled. What was added is *accounting*, not policy:

```
Nav.navigate(to)         -> ResourceManager.begin_transition()   RSS "before"
Loader.onSourceChanged   -> Nav.pageUnloaded(previous)           PAGE_UNLOAD
Loader.status == Ready   -> Nav.pageLoaded(page, ms)             PAGE_LOAD
```

Two traps are baked into that sequence and both are load-bearing:

* **`Loader` emits `sourceChanged` *after* it has loaded a cached component**,
  so a duration measured from that handler is zero. The manager therefore times
  from `begin_transition` — request to on-screen, which is the number a user
  would recognise anyway.
* **The "after" reading is deferred by 400 ms** (`MEASUREMENT_DELAY_MS`). A
  destroyed QML item is deleted on the event loop's next pass, so RSS read in
  the same call stack still contains the page that was just released. In tests
  the same fact appears differently: `QCoreApplication.processEvents` runs at a
  nested loop level and will not deliver a deferred deletion posted at an outer
  one, so `tests/test_shell_lifecycle.py` sends `DeferredDelete` by hand.

### Thresholds — STC's own footprint

`ResourcePolicy` (§4) asks whether the *machine* has room. These ask whether
*STC* does, and both have to agree:

| Level | STC RSS | What happens |
|---|---|---|
| NORMAL | < 2560 MB | nothing |
| WARNING | 2560–2866 MB | the search browser, QML component cache, Start Menu index, `gc.collect()` |
| CRITICAL | 2867–3071 MB | the above, plus the model when it is idle |
| HARD LIMIT | ≥ 3072 MB | the above, and a log line saying the ceiling was hit |

Release hooks are registered in `Application._register_release_hooks`, cheapest
sacrifice first. They re-run at most every 30 s while a level persists, and
immediately when it rises. A hook that raises is logged and skipped.

The search browser is first in that order and is the largest single thing STC
can give back — a guest Chromium with a page open is a few hundred megabytes,
and between searches it is doing nothing. `ResearchService.release()` declines
while a search is in flight, so the rule that a release never cancels work
holds here too, and a two-minute idle timer closes it anyway. See
[RESEARCH_SEARCH.md](RESEARCH_SEARCH.md).

`ResourceManager.headroom_for(mb)` is the gate in front of a model load, and it
is a second, independent question from the policy's: *would STC still be inside
its own ceiling afterwards?* `ModelManager.ensure_loaded` asks it with the real
estimate for the context it is about to use, and refuses rather than attempting
the load.

### Work outlives the page that started it

`stc/runtime/jobs.py` holds the state of anything the user started that is
longer than a page's lifetime. The Assistant submits through
`Commands.submitFor("assistant.ask", text)` and the Search page through
`Research.search(query, mode)` on the `research.search` channel — a deep search
runs for the better part of a minute, which is several page lifetimes; the page
is then free to be destroyed. When it is rebuilt it calls `Commands.jobState(channel)` and
restores itself — still running, finished with this result, or nothing to show.

Three rules, all tested:

* **Navigation never cancels work.** `cancel_all` is called from exactly one
  place: shutdown.
* **Memory pressure never cancels work.** The model release hook checks
  `ModelManager.is_busy` and declines rather than interrupting a generation.
* **`unload` never blocks.** A generation in flight makes `unload(blocking=
  False)` return `False` immediately, because the housekeeping tick that calls
  it runs on the UI thread and waiting there is a freeze, not a pause.

A channel holds at most one running job, which is also what stops a second Ask
starting while the first is still out.

### The lifecycle log

`logs/lifecycle.log`, rotated at 1 MB × 2, separate from `stc.log`, plus the
last 240 records in memory for diagnostics. One record per line:

```
2026-08-19 12:12:40 | PAGE_LOAD   | page=assistant reason=navigation ramBeforeMb=103.5
                                    ramAfterMb=103.9 processRamMb=103.9 availableRamMb=3669
                                    durationMs=186 settleMs=422 level=normal
```

`durationMs` is the operation — request to on-screen for a load, request to
item released for an unload. `settleMs` is how long after it the "after"
reading was taken, kept separate so nobody reads a 400 ms settle as a 400 ms
unload.

Events: `PAGE_LOAD`, `PAGE_UNLOAD`, `RELEASE`, `MEMORY_LEVEL`, `MODEL_LOAD`,
`MODEL_READY`, `MODEL_LOAD_FAILED`, `INFERENCE_START`, `INFERENCE_END`,
`MODEL_UNLOAD`, `JOB_START`, `JOB_RUNNING`, `JOB_COMPLETE`, `JOB_FAILED`,
`JOB_CANCELLED`.

**No user content is ever written to it.** A job record carries its channel and
label; the sentence the user typed stays in memory for the page to restore and
never reaches the file. There is a test that asserts exactly that, because this
is the file a user is most likely to send to somebody else.

### Measured, end to end

Driving the real composition root offscreen — real router, real database, real
Qwen3-1.7B — walking all fourteen pages, asking one question that no rule
matches, navigating away mid-inference and coming back:

| Stage | STC RSS |
|---|---|
| Startup, first page resident | **83 MB** |
| Walking all 14 pages, peak | **120 MB** (the Applications scan) |
| Assistant open, model absent | **105 MB** |
| Peak during inference | **2086 MB** |
| After the model is released | **140 MB** (1892 MB freed) |
| After two further full navigation rounds | **138 MB** |

The model loaded 4.1 s after the request, not when the Assistant opened; the
answer took 55.7 s end to end on this machine; the page was destroyed while it
worked and the result was waiting when it came back. 75 lifecycle records were
written for that session.

Reproduce with `tests/test_shell_lifecycle.py` (no model needed, ~13 s) or by
driving `stc.app.Application` directly with the real weights in `models/`.

---

## 12. Two models, and the rule that only one is resident

STC now runs **two** local models, and the whole of this section exists because
that is the change most capable of undoing everything above it.

| Role | Page | Job | Window | Measured/estimated cost |
|---|---|---|---|---|
| `assistant` | Assistant | one sentence → one `Intent` | 1024 tokens | **1914 MB** measured at peak |
| `chatbot` | Chatbot | conversation, explanation, suggestions | 2048 tokens | ~1977 MB estimated |

Together that is close to **4 GB**, against a 3 GB ceiling. The two are
therefore never both resident on this product's hardware, and that is enforced
rather than intended: `stc/runtime/arbiter.py` is asked before every load and
releases the other role's model first.

### The default is neither

Both models are absent at rest, and **opening a page loads nothing**. That is
worth stating precisely because it is the behaviour most likely to be
"optimised" away by someone who thinks a page should prepare itself:

* navigating to the Assistant or the Chatbot calls
  `ModelArbiter.request_exclusive(role)`, which *releases* the other role's
  model and loads nothing;
* the first request that genuinely needs inference is what loads one;
* the idle timer, memory pressure, and the next page change all release it.

Measured on the baseline machine, with the real weights:

| Stage | STC RSS |
|---|---|
| Assistant page open, no request made | **48 MB** |
| Model loaded (2.8 s) | **1502 MB** |
| Peak during inference (3.0 s) | **1914 MB** |
| Chatbot opened — assistant model released | **48 MB** |

### The three gates

A load passes three independent checks, in this order, and the order is
load-bearing:

1. **`ModelArbiter`** — is the other model resident, may they coexist, and is
   it safe to release it?
2. **`ResourcePolicy`** — does the *machine* have room?
3. **`ResourceManager.headroom_for`** — would *STC* stay under 3 GB?

Exclusivity comes first because both of the gates below it measure free
memory, and on an 8 GB machine the memory the resident model is holding is
exactly the memory the next one needs. An earlier arrangement asked the policy
first: it refused, so the eviction that would have satisfied it never ran, and
the second model could never load at all. `tests/test_dual_model.py::
test_evicting_one_model_is_what_makes_room_for_the_other` pins the fix.

### The high-end exception, and why it never fires

Both models *may* coexist when every one of these is measured true at the
moment of the second load:

| Condition | Threshold | Baseline machine |
|---|---|---|
| Available RAM | ≥ 10240 MB | 6731 MB — fails |
| Logical cores | ≥ 6 | 4 — fails |
| GPU with its own memory | ≥ 4096 MB | 1024 MB — fails |
| Runtime can address the GPU | required | CPU-only build — fails |
| STC's own projected footprint | < 3072 MB | ~3900 MB — fails |

The GPU condition has two halves and the second is the one that matters. An
Intel HD 520 *is* a GPU; reading "a GPU is present" as "work can be offloaded"
is precisely how a two-core laptop ends up running two models on two cores. So
`hardware.GpuInfo.suitable` requires that the installed llama.cpp build report
`llama_supports_gpu_offload()`, which on a stock STC install is false.

**With the current pair of models the exception is unreachable on every
machine**, because the last row fails everywhere: 4 GB of models does not fit a
3 GB ceiling, however large the workstation. The detection is real, measured
and logged; the product ceiling simply wins. That is stated plainly here rather
than left as a surprise, and
`test_the_product_ceiling_overrules_qualifying_hardware` asserts it, while
`test_the_dual_admission_path_works_when_the_budget_allows_it` exercises the
admission branch with the ceiling lifted so it is not dead code.

### Sessions are never interrupted

A model that is mid-generation is never released, by anything:

* a **page change** marks it and moves on; `ModelArbiter.tick`, driven by the
  housekeeping timer, releases it once the request has genuinely finished;
* a **competing load** is refused — "The assistant is still working on the
  previous request." — rather than the running one being killed;
* **memory pressure** skips it and tries again on a later tick.

The refusal is immediate in every case. An unload that *waited* for an
inference would freeze the UI thread for the length of it, which is the same
bug wearing a different hat.

### What the log records

`MODEL_LOAD_REQUEST`, `MODEL_ADMITTED`, `MODEL_EVICTED`,
`MODEL_ADMISSION_REFUSED`, `MODEL_RELEASE_DEFERRED`, `DUAL_MODEL_CHECK`,
`DUAL_MODEL_APPROVED`, alongside the existing `MODEL_LOAD` / `MODEL_READY` /
`MODEL_UNLOAD` and the new `CHAT_START` / `CHAT_END` and
`ASSISTANT_REQUEST` / `ASSISTANT_COMPLETE`.

Every one carries the **role**, never the model. Two reasons, and they are
different: the interface deliberately does not name a model (see
`CHATBOT.md` §5), and repeating the name in the log — the file a user is most
likely to send to somebody else — would undo that for no benefit. The
identities remain in `model_registry.py` and in `ModelManager.describe()`.


---

## 13. The cheapest inference is the one that does not happen

§12 covers keeping models out of memory. This is about not needing them.

`stc/nlp/` resolves most requests without any model at all — normalization,
fuzzy matching over a closed vocabulary, exact date arithmetic, slot
extraction, and a five-layer intent resolver that escalates only when the cheap
layers abstain. `docs/CHATBOT.md` describes it; what belongs here is what it
costs.

Measured on the baseline machine, real weights installed and available:

| Request | Time | Model loaded | STC RSS |
|---|---|---|---|
| "add a task to call the supplier tomorrow at 5" | 0.02 s | no | 29 MB |
| "create project Website Refresh" | <0.01 s | no | 29 MB |
| "what tasks are still pending?" | <0.01 s | no | 29 MB |
| "what should I work on next?" | <0.01 s | no | 29 MB |
| "search for python type hints" | 0.16 s | no | 44 MB |
| "What can you help me with?" | 17.4 s | yes | 1736 MB |
| "How should I break a big project into tasks?" | 12.5 s | yes | 1738 MB |

Five of seven answered with the process at **29-44 MB**. The two that reached
the model cost roughly six hundred times as long and sixty times the memory,
which is the entire argument for the layer: a request the rules can answer must
never wake a 1.5 GB allocation.

The conversational model itself, measured: 3.0 s to load, 2048-token window,
~9.7 tokens/second, 1738 MB peak with a conversation in flight, 65 MB after
unload. Both models remain subject to the arbiter, the policy and the 3 GB
process ceiling exactly as before — the NLP layer changes how *often* they
load, not what happens when they do.
