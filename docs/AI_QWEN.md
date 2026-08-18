# Local AI — Qwen3-1.7B

STC runs a small language model **entirely on the user's CPU**, in-process,
from a quantised file on disk. No OpenAI, Gemini, Claude, OpenRouter, cloud
inference, or paid service is used, and nothing is transmitted anywhere.

STC is **not a chatbot**. The model has one job: turn a sentence the
deterministic resolver could not parse into a structured intent.

---

## 1. Model

**Default: Qwen3-1.7B, Q4_K_M GGUF.**

| Property | Value |
|---|---|
| Model id | `qwen3-1.7b-q4_k_m` |
| Repository | `unsloth/Qwen3-1.7B-GGUF` |
| File | `Qwen3-1.7B-Q4_K_M.gguf` |
| Format | GGUF |
| Quantisation | Q4_K_M (4-bit) |
| Parameters | 1.7B |
| Disk | 1.03 GB (verified) |
| RAM (weights) | ~1056 MB |
| RAM (KV cache) | ~113 MB per 1K tokens (measured) |
| **RAM total @ 1024** | **~2003 MB (measured)** |
| Context | **1024, and 1024 is a ceiling** — see §6 |
| Chat format | ChatML |
| Thinking | hybrid; suppressed with `/no_think` (§2) |
| SHA-256 | `b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897` |
| Licence | Apache-2.0 |

**Why 1.7B rather than the 4B this document used to describe.** The whole
application plus the model has to fit an 8 GB machine alongside the operating
system and a browser, and the 4B did not leave room: measured, it peaked at
5387 MB at 8K context, and the application around it added ~150 MB. The 1.7B
peaks at **2003 MB** at STC's window, which is the difference between a budget
with slack and one without.

The accuracy cost is real but small in this application, and the reason is
structural rather than hopeful: the deterministic resolver answers the common
phrasings without a model at all (measured at 5.6 ms for three commands, with
the model never loaded), so the model only ever sees genuinely novel sentences.
Verified end-to-end on the baseline machine after the switch:

| Sentence | Result |
|---|---|
| "I need to remember to renew the office insurance next week" | `CREATE_TASK`, title and date correct |
| "put a client call in the calendar for friday afternoon" | `CREATE_EVENT`, date and time correct |

**It is a hybrid model, and that is its one cost.** Unlike the 4B-Instruct-2507
line, Qwen3-1.7B has a thinking mode, so it must be suppressed explicitly. That
is not optional at this window size — left on, the model spends most of 1024
tokens deliberating about a sentence that needs no deliberation. See §2.

### Alternatives in the registry

| Model | Disk | RAM | When |
|---|---|---|---|
| `qwen3-4b-instruct-2507-q4_k_m` | 2.33 GB | ~5.4 GB @ 8K | A machine with 16 GB and a preference for accuracy over footprint. No thinking mode |
| `qwen3-4b-q4_k_m` (hybrid) | 2.4 GB | ~5.4 GB @ 8K | Documented fallback; needs `/no_think` |

Both remain in the registry with their own measured numbers — `runtime_overhead_mb`
is per-descriptor precisely because a 1.7B model does not pay a 4B model's
compute-buffer cost. Note that STC clamps *any* model to 1024 tokens (§6), so
selecting a 4B here buys accuracy, not context.

Adding a model is a **data change** in `stc/intelligence/model_registry.py` —
no code changes. That is the mechanism that keeps the default replaceable.

---

## 2. Runtime

**`llama-cpp-python`** (`pip install "smart-titan-controls[ai]"`).

Chosen because it runs GGUF quantisations on plain x86-64 with no GPU, no
service to install, and no network at inference time — the only widely
available runtime that satisfies STC's constraints on an i5-6300U.

Load configuration:

| Setting | Value | Why |
|---|---|---|
| `n_ctx` | `clamp_context(...)`, so at most **1024** | The ceiling is applied here as well as in the manager: this is the last point at which a number can be wrong before it becomes an allocation |
| `n_gpu_layers` | `0` | CPU-only by design; no GPU is assumed |
| `use_mmap` | `True` | Let the OS page weights; keeps the resident set down |
| `use_mlock` | `False` | **Never pin.** Pinning on 8 GB invites OOM |
| `n_batch` / `n_ubatch` | `min(256, n_ctx)` | Together these size the largest buffer ggml allocates. A batch larger than the window would allocate for tokens that can never be resident |
| `n_threads` | physical cores (a core is reserved only on quad-core and above) | Never logical cores. `ResourcePolicy` still forces 1 under pressure |
| `logits_all` | `False` | Not needed; costs memory |

Inference:

| Setting | Value |
|---|---|
| `max_tokens` | `Budget.output_tokens` — at most a quarter of the window, and at least 96 |
| `temperature` | 0.2 |
| `top_p` | 0.9 |
| `response_format` | `{"type": "json_object"}` — constrained decoding, so the parser never sees prose |

### Non-thinking mode

Qwen3-1.7B is a hybrid model. `prompts.THINKING_SUPPRESSION` prefixes every
user prompt with `/no_think`, which is applied whenever
`descriptor.supports_thinking and not config.thinking` — so it follows the
model, not a hard-coded assumption, and setting `ai.thinking` turns it back on
for a deployment that genuinely wants reasoning.

Suppression is belt-and-braces rather than trusted: the model still emits an
empty `<think></think>` block, and `schema.parse_model_output` strips think
blocks before parsing. A model that ignored the instruction entirely would
produce unparseable output, which becomes `UNKNOWN` — never an executed
action.

The `SlmRuntime` protocol is the replaceability seam: five methods (`load`,
`generate`, `count_tokens`, `unload`, `describe`). `count_tokens` exists so the
context budget measures with the *model's own* tokenizer rather than a
heuristic; a backend that cannot answer raises, and the budget falls back to a
deliberately pessimistic character estimate. The seam is exercised in tests by
a stub runtime, which proves it is real rather than notional.

### Unloading actually unloads

`unload()` closes the Llama object, drops the reference, **and then** collects.
The order is the substance: `gc.collect()` while the attribute still referenced
the object would walk the heap and free nothing. Verified end-to-end — resident
memory goes from 2005 MB with the model loaded to 109 MB after release.

---

## 3. The context ceiling

**1024 tokens, and it is a ceiling rather than a default.** The KV cache is the
one allocation in STC that scales without bound, and turning one sentence into
one small JSON object has no honest use for more.

A constant alone would be a comment. What makes it real is that every stage
measures against it:

| Stage | Mechanism |
|---|---|
| Configuration | `core.limits.clamp_context` is the **only** path by which a context size reaches llama.cpp. A settings file or `STC_INTELLIGENCE_CONTEXT_TOKENS=8192` is read, and then clamped |
| Resource policy | `effective_context` applies the mode's ceiling and then the product's |
| Model manager | Clamps again before the load, and again before each generation |
| Runtime | Clamps a third time, because this is the last point before an allocation |
| Prompt | `context_budget.plan` divides the window; `fit` renders the richest prompt that fits what is left |

`core/limits.py` holds the constant, not `intelligence/`. That is not
tidiness: the resource policy needs the same number, and the first attempt —
defining it in `intelligence/` — produced a genuine import cycle, since
`intelligence` imports `runtime.policy`. `tests/test_architecture.py` now lists
`runtime` in `FORBIDDEN_IMPORTS` so it cannot recur.

### The prompt had to shrink to fit

The prose action catalogue this project shipped with measured **~1080 tokens**.
At a 1024-token window it did not fit *before the user had said anything* — and
llama.cpp does not raise for that. It discards the front of the prompt, which
here would be the rules and half the catalogue, and answers from the remainder.
No error, no log line.

So the catalogue is rendered in a terse notation instead:

```
CREATE_TASK !title ?date,time,priority,project,notes
```

`!` marks required entities, `?` optional. The action names carry the meaning
the descriptions used to, at roughly a fifth of the cost. Measured with the
model's own tokenizer: **639 tokens** for the full prompt including four
few-shot examples, against a 792-token allowance.

`build_prompt_variants()` offers five detail levels, richest first, and `fit`
picks the richest that fits. Examples are dropped before catalogue detail,
because a model that has seen the whole action list can still pick the right
action from a bare name, while one that never saw an action cannot emit it at
all. Every variant still lists every model-allowed action — there is a test.

### No conversation state

`IntelligenceService` builds exactly two messages per call — a system prompt
and the user's sentence — and keeps nothing. The context cost of the thousandth
command is identical to the first.

That is a memory decision as much as a design one: a rolling chat history grows
without limit inside a fixed window, and the first thing it would push out is
the action catalogue. `GenerationRequest` has no history field, so there is
nowhere for one to accumulate.

Command history *is* recorded, to SQLite, for the Activity page. It is never
fed back to the model.

---

## 4. Installation

Weights are **not shipped** and **never downloaded automatically**. Downloading
2.4 GB is a decision the user makes.

The download is **resumable**: a dropped connection retries with an HTTP
Range request rather than restarting, which a 2.3 GB transfer needs.

```bash
python scripts/fetch_model.py --list      # what's available
python scripts/fetch_model.py --check     # what's installed
python scripts/fetch_model.py             # fetch the default
python scripts/fetch_model.py --model qwen3-4b-instruct-2507-q4_k_m
```

Weights land in `models/` (git-ignored). `scripts/fetch_model.py` is the only
part of STC that touches the network, and the application never calls it.

**With no model installed, STC runs normally** on the deterministic command
path and says so on the Settings page.

---

## 5. Lifecycle

```
ABSENT ──(first escalation)──► LOADING ──► READY ──(idle 5 min)──► ABSENT
   ▲                                         │
   └──────────(memory pressure)──────────────┘
```

* **Lazy.** Never preloaded. The model loads on the first command the resolver
  cannot handle. A session of ordinary commands never loads it at all.
* **Warm.** Once resident it stays for 5 minutes of inactivity
  (`ai.idle_unload_seconds`, configurable 30–3600 s).
* **Released** on idle timeout, on memory pressure, or on user request.
* **Serialised.** Loading and inference run on the single `stc-heavy` worker.
  Never on the UI thread — a load takes seconds on a 6th-gen i5.
* **Failure is sticky.** A failed load is not retried per command; the user
  retries deliberately from Settings.

Housekeeping runs every 30 s — deliberately slow, because a frequent timer
would itself defeat the lightweight footprint.

---

## 6. What the model does

Understands and extracts entities for: create / edit / delete / complete /
schedule / reschedule task; create / edit / delete project; list and search
tasks; open and close applications; open folders, files and URLs; web search;
navigate within STC; ambiguous phrasings; and missing information.

Extracted entities: `title`, `name`, `date`, `time`, `priority`, `project`,
`task`, `target`, `query`, `body`, `status`, `duration`.

### It must never

* execute a shell command or PowerShell
* execute arbitrary Python
* control Windows directly
* touch SQLite
* modify application files
* browse the internet
* originate `CHANGE_SETTING`
* confirm its own destructive action

These are prevented **structurally**, not by instruction: the package exports a
dataclass and holds no reference to any service. See
[COMMAND_ARCHITECTURE.md](COMMAND_ARCHITECTURE.md) §1.

---

## 7. Structured output

```json
{
    "intent": "CREATE_TASK",
    "entities": {
        "title": "Finish STC presentation",
        "date": "2026-08-10",
        "time": "17:00",
        "priority": "normal"
    },
    "confidence": 0.93
}
```

Schema in `stc/intelligence/schema.py` (`INTENT_JSON_SCHEMA`).

The prompt injects the action catalogue **from the live vocabulary**, so it
cannot drift from what the validator accepts, and injects today's date, because
"tomorrow" is meaningless without it. The system prompt is rebuilt per call for
that reason — a prompt cached across midnight resolves relative dates wrongly.

### Parsing is forgiving in form, strict in meaning

Real models wrap JSON in code fences, prefix it with a sentence, or emit
`<think>` blocks. The parser strips fences and think-blocks, then scans for a
balanced object while tracking string state so a brace inside a title doesn't
end it early. It also accepts near-misses (`action` for `intent`, `args` for
`entities`).

What it never does is **invent meaning**. Anything unparseable becomes
`UNKNOWN` at zero confidence, which the validator rejects. A bad generation
degrades to "I didn't understand", never to an executed action — there is a
test asserting exactly that.

---

## 8. Responses

`stc/intelligence/responses.py`. **The model does not write replies.**
Generating prose would double inference cost for no benefit and reintroduce the
risk of the model saying something STC did not authorise.

Replies are short, factual, and about what just happened. Variation is
**controlled, not random**:

* variants for one outcome are semantically identical, differing only in wording;
* a rotating cursor per outcome means the same phrasing never repeats
  back-to-back, and the sequence is reproducible in tests;
* greetings are reserved for `ASSISTANT_ACTIVATED` — ordinary commands get an
  acknowledgement, never a hello.

Activation is time-aware and uses the user's name when set:
"Morning boss." / "Hi Muneeb, I'm ready." / "Evening boss. Still going?"

---

## 9. Configuration

`IntelligenceConfig` in `stc/core/config.py`; override in
`data/config/settings.json` or via `STC_INTELLIGENCE_*`.

| Key | Default | Note |
|---|---|---|
| `enabled` | `true` | |
| `model_id` | `qwen3-1.7b-q4_k_m` | |
| `context_tokens` | `1024` | **Clamped, not merely defaulted.** Raising it has no effect |
| `min_context_tokens` | `1024` | Equal to the ceiling, deliberately — see below |
| `max_output_tokens` | `192` | Down from 256: at a 1024 window every token reserved for the answer is one the catalogue cannot use |
| `temperature` | `0.2` | |
| `threads` | `0` (auto) | Physical cores, never logical |
| `thinking` | `false` | Enforced with `/no_think`, not assumed |
| `idle_unload_seconds` | `300` | |
| `required_free_ram_mb` | `2100` | Measured 1024-token peak is 2003 MB |

**Why `min_context_tokens` equals the ceiling.** Shrinking the window used to
be the first thing the resource policy did under pressure. At 1024 tokens that
is no longer worth doing: halving it to 512 saves **58 MB of 2003** — under 3% —
because the KV cache is now small next to the weights and the compute buffers,
and the smaller window forces the prompt down to its lean rendering, which
measurably degrades the answer. Measured at 512, the same two sentences that
parse correctly at 1024 produced `UNKNOWN` and a malformed intent.

So the degradation ladder is now **single-thread inference, then refuse new
loads, then unload** — and STC would rather decline than serve a worse answer
to save 3%. The lean prompt variants are kept regardless, because the catalogue
grows every time an action is added and `fit` degrading gracefully is what stops
that growth from silently truncating the prompt one day.

---

## 10. Measured performance

Real numbers, not estimates: the actual GGUF loaded through llama-cpp-python
0.3.18 on the baseline-class machine (2 physical / 4 logical cores, 12 GB),
each configuration in a fresh process, peak working set sampled after
inference.

### Qwen3-1.7B Q4_K_M (current default)

| ctx | threads | load | peak RSS | first answer | later answers |
|---|---|---|---|---|---|
| 512 | 2 | 3.6 s | 1945 MB | 12.3 s | 5.4 s |
| 1024 | 4 | 3.1 s | 2003 MB | 35.7 s | 14.2 s |

End-to-end through the whole application — real composition root, real router,
real database:

| | |
|---|---|
| After startup, model absent | **72.6 MB** |
| Three deterministic commands | **5.6 ms**, model still absent |
| Escalated command (load + first answer) | 39.5 s |
| Second escalated command | 11.5 s |
| **Peak with the model loaded** | **2061 MB** |
| After `release()` | **109 MB** |

### Against the Qwen3-4B it replaced

| | Qwen3-4B @ 8K | Qwen3-1.7B @ 1024 |
|---|---|---|
| Peak RSS (model) | 5387 MB | **2003 MB** |
| Peak RSS (application + model) | ~5.5 GB | **2061 MB** |
| Load | 6.8 s | **3.1 s** |
| First answer after a load | ~144 s | **~36 s** |
| Later answers | 11.9–16.2 s | **11.5–14.2 s** |

Three things follow, and they are the reason the defaults are what they are.

**The first answer still costs the most.** It is prompt evaluation: the system
prompt is processed once and then reused from llama.cpp's KV cache. Compacting
the prompt from ~1080 to 639 tokens is most of why this fell from ~144 s to
~36 s — there is simply less to evaluate. What matters more is that the user
rarely meets it: the deterministic resolver answers the common phrasings in
well under a millisecond, so the model is only reached for genuinely novel
sentences.

**Threads help the steady state, not the first answer.** Physical cores, and
never every logical thread; `ResourcePolicy` still forces 1 under pressure.

**Context costs memory, not speed** — but at this size it costs so little
memory that it is no longer a useful lever. See §9.

> An i5-6300U will be slower than the numbers above. Treat 11–15 s as the floor
> for a model-backed answer on the baseline, and ~35 s for the first one after
> a load. If that is unacceptable for a deployment, the honest answer is to
> leave `ai.enabled` off and rely on the deterministic vocabulary, which is
> what STC does by default when no weights are installed.

---

## 11. Hardware

| | Minimum | Recommended |
|---|---|---|
| Desktop CPU | i5 3rd gen+ | i5 6th gen+ |
| Laptop CPU | i5 6th gen+ | i5 8th gen+ |
| RAM | 8 GB | 12 GB |
| Storage | SSD | SSD |
| GPU | none required | none required |

Baseline test machine: **i5-6300U, 8 GB DDR4, NVMe SSD, Intel HD 520.**

On 8 GB, the whole application with Qwen3-1.7B loaded peaks at **2.06 GB**
measured, which leaves the OS and a browser real room — the 4B at 8K needed
~5.5 GB, and did not. The policy in
[RESOURCE_MANAGEMENT.md](RESOURCE_MANAGEMENT.md) still refuses loads and
unloads under pressure, and the deterministic path still handles most commands
without loading anything; the difference is that the budget now has slack in it
rather than depending on those mechanisms firing.
