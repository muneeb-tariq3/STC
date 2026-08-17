# Local AI — Qwen3-4B

STC runs a small language model **entirely on the user's CPU**, in-process,
from a quantised file on disk. No OpenAI, Gemini, Claude, OpenRouter, cloud
inference, or paid service is used, and nothing is transmitted anywhere.

STC is **not a chatbot**. The model has one job: turn a sentence the
deterministic resolver could not parse into a structured intent.

---

## 1. Model

**Default: Qwen3-4B-Instruct-2507, Q4_K_M GGUF.**

| Property | Value |
|---|---|
| Model id | `qwen3-4b-instruct-2507-q4_k_m` |
| Repository | `unsloth/Qwen3-4B-Instruct-2507-GGUF` |
| File | `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` |
| Format | GGUF |
| Quantisation | Q4_K_M |
| Parameters | 4B |
| Disk | 2.33 GB (verified) |
| RAM (weights) | ~2.4 GB |
| RAM (KV cache) | ~141 MB per 1K tokens (measured) |
| **RAM total @ 8K** | **~5.4 GB (measured)** |
| **RAM total @ 2K** | **~4.5 GB (measured)** |
| Context (default) | 8192 |
| Context (max) | 262144 (native; STC uses 8192) |
| Chat format | ChatML |
| GGUF version | 3 · 398 tensors · file_type 15 (Q4_K_M) |
| SHA-256 | `3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597` |
| Licence | Apache-2.0 |

> **On the repository.** Qwen publishes Instruct-2507 as safetensors only —
> there is no official GGUF for this variant, and `Qwen/Qwen3-4B-Instruct-2507-GGUF`
> does not exist (Hugging Face answers 401 for missing repos, which is how
> this was found). `unsloth/…` is the most-used community conversion and
> carries the same Apache-2.0 licence. The *hybrid* Qwen3-4B below does have
> an official `Qwen/Qwen3-4B-GGUF` release.

**Why the `-Instruct-2507` line rather than the hybrid Qwen3-4B?** The hybrid
model has a thinking mode that must be explicitly suppressed, and can still
spend tokens deciding not to think. The Instruct model has no thinking mode at
all. For "one sentence in, small JSON out", that is strictly better.

### Alternatives in the registry

| Model | Disk | RAM @ 8K | When |
|---|---|---|---|
| `qwen3-4b-q4_k_m` (hybrid) | 2.4 GB | ~3.0 GB | If reasoning is wanted later; needs `/no_think` |
| `qwen3-1.7b-q4_k_m` (`unsloth/`) | 1.1 GB | ~1.5 GB | 8 GB machines that cannot spare 3 GB. Lower accuracy on ambiguous phrasing; the deterministic resolver carries proportionally more |

Adding a model is a **data change** in `stc/intelligence/model_registry.py` —
no code changes. That is the mechanism that keeps Qwen3-4B replaceable.

---

## 2. Runtime

**`llama-cpp-python`** (`pip install "smart-titan-controls[ai]"`).

Chosen because it runs GGUF quantisations on plain x86-64 with no GPU, no
service to install, and no network at inference time — the only widely
available runtime that satisfies STC's constraints on an i5-6300U.

Load configuration:

| Setting | Value | Why |
|---|---|---|
| `n_gpu_layers` | `0` | CPU-only by design; no GPU is assumed |
| `use_mmap` | `True` | Let the OS page weights; keeps resident set down |
| `use_mlock` | `False` | **Never pin.** Pinning 2.5 GB on an 8 GB machine invites OOM |
| `n_batch` | `256` | Modest; prompts are short |
| `n_threads` | physical cores (a core is reserved only on quad-core and above) | Measured on the 2-core baseline: 1 thread gives 16.0 s per answer, 2 threads 11.9 s. Reserving a core there taxed every answer by 35% to protect a UI thread that is idle waiting for it. `ResourcePolicy` still forces 1 under pressure |
| `logits_all` | `False` | Not needed; costs memory |

Inference:

| Setting | Value |
|---|---|
| `max_tokens` | 256, hard-capped by `IntelligenceConfig.max_output_tokens` |
| `temperature` | 0.2 |
| `top_p` | 0.9 |
| `response_format` | `{"type": "json_object"}` — constrained decoding, so the parser never sees prose |

The `SlmRuntime` protocol is the replaceability seam: four methods (`load`,
`generate`, `unload`, `describe`). It is exercised in tests by a stub runtime,
which proves the seam is real rather than notional.

---

## 3. Installation

Weights are **not shipped** and **never downloaded automatically**. Downloading
2.4 GB is a decision the user makes.

The download is **resumable**: a dropped connection retries with an HTTP
Range request rather than restarting, which a 2.3 GB transfer needs.

```bash
python scripts/fetch_model.py --list      # what's available
python scripts/fetch_model.py --check     # what's installed
python scripts/fetch_model.py             # fetch the default
python scripts/fetch_model.py --model qwen3-1.7b-q4_k_m
```

Weights land in `models/` (git-ignored). `scripts/fetch_model.py` is the only
part of STC that touches the network, and the application never calls it.

**With no model installed, STC runs normally** on the deterministic command
path and says so on the Settings page.

---

## 4. Lifecycle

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

## 5. What the model does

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

## 6. Structured output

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

## 7. Responses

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

## 8. Configuration

`IntelligenceConfig` in `stc/core/config.py`; override in
`data/config/settings.json` or via `STC_INTELLIGENCE_*`.

| Key | Default |
|---|---|
| `enabled` | `true` |
| `model_id` | `qwen3-4b-instruct-2507-q4_k_m` |
| `context_tokens` | `8192` |
| `min_context_tokens` | `2048` |
| `max_output_tokens` | `256` |
| `temperature` | `0.2` |
| `threads` | `0` (auto) |
| `thinking` | `false` |
| `idle_unload_seconds` | `300` |
| `required_free_ram_mb` | `5400` (measured 8K peak) |

---

## 9. Measured performance

Real numbers, not estimates: the actual GGUF loaded through llama-cpp-python
0.3.18 on the baseline-class machine (2 physical / 4 logical cores, 12 GB), each
configuration in a fresh process.

| ctx | threads | load | peak RSS | first answer | later answers |
|---|---|---|---|---|---|
| 2048 | 1 | 7.6 s | 4519 MB | 144 s | 16.0 s |
| 8192 | 1 | 6.8 s | 5387 MB | 148 s | 16.2 s |
| 2048 | 2 | 8.2 s | 4461 MB | 146 s | 12.4 s |
| 8192 | 2 | 7.0 s | 5388 MB | 144 s | 11.9 s |
| 2048 | 4 | 6.0 s | 4519 MB | 140 s | 10.4 s |

Three things follow, and they are the reason the defaults are what they are.

**The first answer costs about two minutes; every answer after it costs ten to
sixteen seconds.** The gap is prompt evaluation — the ~1,100-token system prompt
and few-shot block are processed once and then reused from llama.cpp's KV cache.
Nothing in STC's control makes the first one fast on this class of CPU. What it
does do is make sure the user rarely meets it: the deterministic resolver
answers the common phrasings in well under a millisecond, so the model is only
reached for genuinely novel sentences.

**Threads help the steady state, not the first answer.** Hence physical cores
rather than physical-minus-one on a dual-core; see §2.

**Context size costs memory, not speed.** 2K and 8K answer at the same rate and
differ by ~870 MB resident, which is exactly why context is the knob
`ResourcePolicy` turns under pressure.

> An i5-6300U will be slower than the numbers above — fewer and older cores.
> Treat 10–16 s as the floor for a model-backed answer on the baseline, and
> expect the first one after a load to be minutes. If that is unacceptable for
> a given deployment, the honest answer is to leave `ai.enabled` off and rely
> on the deterministic vocabulary, which is what STC does by default when no
> weights are installed.

---

## 10. Hardware

| | Minimum | Recommended |
|---|---|---|
| Desktop CPU | i5 3rd gen+ | i5 6th gen+ |
| Laptop CPU | i5 6th gen+ | i5 8th gen+ |
| RAM | 8 GB | 12 GB |
| Storage | SSD | SSD |
| GPU | none required | none required |

Baseline test machine: **i5-6300U, 8 GB DDR4, NVMe SSD, Intel HD 520.**

On 8 GB the 4B model at 8K context (~3.0 GB) fits with the OS and a browser
running, but there is little slack — which is exactly why the policy in
[RESOURCE_MANAGEMENT.md](RESOURCE_MANAGEMENT.md) shrinks context and unloads
under pressure, and why the deterministic path handles most commands without
loading anything.
