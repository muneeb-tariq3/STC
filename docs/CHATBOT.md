# The Chatbot and the NLP layer

STC has two AI-facing pages. The **Assistant** takes a command and runs it. The
**Chatbot** talks, answers from your data, recommends, *and* runs commands —
through the same validator and the same dispatcher, with no second
implementation of anything.

This document covers the Chatbot and the local language layer underneath it.
`COMMAND_ARCHITECTURE.md` covers the pipeline they both feed;
`RESOURCE_MANAGEMENT.md` §12 covers the two models sharing one machine.

---

## 1. The order of work

The expensive step is last, and everything else exists to avoid reaching it.

```
message
  → normalize                    protects names, quotes, paths, times     µs
  → deterministic retrieval      "what's due today" answers itself        µs
  → NLP layers 1-4               verb, object, slots, dates, typos        ~1 ms
  → decision (confidence × risk)
       EXECUTE → validator → dispatcher → service → confirmation
       CLARIFY → one question, or the model if it can settle it
       REFUSE  → conversation
  → model                        only the residue                    12-17 s
```

Measured on the baseline machine (i5-6300U, 12 GB), real weights, real database:

| Request | Time | Model | RSS |
|---|---|---|---|
| "add a task to call the supplier tomorrow at 5" | **0.02 s** | no | 29 MB |
| "create project Website Refresh" | **<0.01 s** | no | 29 MB |
| "what tasks are still pending?" | **<0.01 s** | no | 29 MB |
| "what should I work on next?" | **<0.01 s** | no | 29 MB |
| "search for python type hints" | **0.16 s** | no | 44 MB |
| "What can you help me with?" | 17.4 s | yes | 1736 MB |
| "How should I break a big project into tasks?" | 12.5 s | yes | 1738 MB |

Five of seven never touched the model. That ratio is the design; the layers
below are how it is achieved.

---

## 2. The five layers

`stc/nlp/pipeline.py`. Each layer is cheaper than the one below it, and each
only runs when the one above abstains.

| Layer | What it does | Confidence |
|---|---|---|
| 1 · exact | `DeterministicResolver`, unchanged and *called*, not reimplemented | 1.00 |
| 2 · keyword | verb phrases, then verb + object composition | 0.90 |
| 3 · fuzzy | the same, tolerating typos in the verb and the noun | ≤0.78 |
| 4 · slots | dates, priorities, projects, targets, titles | — |
| 5 · model | only what the first four could not settle | ≤0.90 |

Layer 1 is the existing resolver and is deliberately strict: it matches
phrasings it is certain about and abstains otherwise. Layers 2 and 3 exist
because that strictness leaves "could you open chrome for me please"
unmatched — normalization plus keyword matching resolves it without waking
anything.

**Layer 2 is compositional, not just a phrase list.** "delete the budget task"
is not a substring of any phrase in the table; a verb (`delete`) and an object
noun (`task`) in one sentence compose to `DELETE_TASK`. Before that existed,
whole-clause fuzzing matched `UPDATE_TASK` at 0.41 — a wrong action arrived at
confidently enough to be worth refusing, which is not the same as being right.

---

## 3. Normalization that does not destroy meaning

`stc/nlp/text.py`. Aggressive normalization is only safe if the parts that
carry meaning are taken out of the way first:

```
Remind me to email "Q3 Board Deck" to bob@acme.com tomorrow at 5
→  remind me to email ⟦0⟧ to ⟦1⟧ tomorrow at 5
→  placeholders restored verbatim afterwards
```

Quoted text, URLs, email addresses, Windows paths, filenames, clock times and
ISO dates survive byte-for-byte. Everything between them is lowercased,
de-duplicated, expanded (`don't` → `do not`) and stripped of politeness.

Two bugs found by the tests here are worth recording, because both were
invisible to casual use:

* the single-quote pattern matched from one contraction's apostrophe to the
  next, so `"don't don't"` protected `t don` as a quoted title;
* the optional article in the title pattern had no trailing `\s+`, so it ate
  the "a" of "add" and `add a note about X` produced the title `dd a note
  about X` — a failure invisible in every test whose verb did not start with a
  vowel.

---

## 4. Fuzzy matching against a closed vocabulary

`stc/nlp/fuzzy.py`. Three rules:

* **Known things only.** Candidates come from the action vocabulary, the page
  list, installed applications, or the user's own project titles. There is no
  general-purpose spell checker, because correcting an unknown word is a guess.
* **A score, never a silent substitution.** Every match carries the similarity
  that produced it, and corrections are reported to the user — "Read *chrom*
  as *Google Chrome*". A correction nobody can see is one nobody can dispute.
* **Stricter when the mistake costs more.** `STRICT_THRESHOLD` (0.92) applies
  to destructive targets. Turning "delete the drift task" into "the draft task"
  is not a convenience.

`ALIASES` handles what no edit distance ever will: `vsc` → Visual Studio Code
is not a misspelling, it is a different string meaning the same thing.

RapidFuzz when installed, `difflib` when not; the fallback is covered by tests
because STC must run without its optional extras. One trap worth knowing:
RapidFuzz's `WRatio` is **case-sensitive without a processor**, and omitting
`default_process` made every application typo fail to match while the
hand-lowercasing `score()` looked perfectly healthy.

---

## 5. Dates and times

`stc/nlp/temporal.py`. The model is never asked to do arithmetic on a calendar:
it is bad at it, slow at it, and has no reliable idea what today is.

```
tomorrow at 5   → 2026-08-21 17:00      in 2 hours     → +2h, both explicit
tomorrow        → 2026-08-21, no time   after 30 mins  → +30m
tonight         → today 20:00           friday         → the coming Friday
next monday     → next week's Monday    add 3 tasks    → no time at all
```

Two distinctions the code makes and most parsers do not:

* **Explicit versus implied.** "Tomorrow" carries no time; defaulting it to
  09:00 invents a commitment the user never made. `time_explicit` records
  which it was, and the caller decides whether a default is appropriate.
* **A quantity is not a clock.** "add 3 tasks" must not set a deadline of
  three o'clock, so a bare number needs an anchor (`at`), a colon, or a
  meridiem before it is read as a time.

"Next monday" said on Thursday the 20th is the **24th** — the Monday of next
week. Adding seven days to the coming Monday lands a fortnight out, which is
the kind of error only noticed when a deadline passes.

---

## 6. Confidence, and the decision it drives

Every resolution reports `intent`, `confidence`, `entities` and `source`
(`EXACT` / `KEYWORD` / `FUZZY` / `MODEL`). `Resolution.decision()` maps
confidence and risk onto one of three outcomes:

| | Ordinary action | Destructive action |
|---|---|---|
| Execute | ≥ 0.75 | ≥ 0.95 |
| Clarify | ≥ 0.45 | ≥ 0.45 |
| Refuse | below | below |

The same evidence buys less when the action is destructive. A keyword match
scores 0.90 — enough to create a task without asking, not enough to delete one.

Two further gates:

* a **missing required slot** multiplies confidence by 0.6, turning a
  recognised verb with no object into a question rather than a guess;
* an **application that is not installed** drops confidence to 0.5. "Could you
  bring up that browser I use for Google?" parses perfectly and names nothing
  on the machine; at rule confidence it would have been executed, failed, and
  reported as "I couldn't find an application called that". Checking the name
  against what is actually installed turns that into the honest outcome.

---

## 7. Structured model output

`stc/intelligence/chat_schema.py`. When the model *is* consulted for an action,
it must return one of exactly two shapes:

```json
{"type":"action","intent":"CREATE_TASK",
 "entities":{"title":"Finish presentation","date":"2026-08-20"},
 "confidence":0.93}

{"type":"conversation","response":"..."}
```

Anything else — malformed JSON, an unknown action, an action outside
`MODEL_ALLOWED`, a shape that is neither — degrades to conversation or to
nothing. **It never degrades to an execution.** That is the single rule the
module exists to keep, and it is parametrised over six malformed inputs in
`tests/test_nlp.py`.

Ordinary conversation uses no JSON at all. Asking a 1.5B model to wrap a
paragraph in JSON is a reliability cost paid on every turn for no benefit.

What the model receives is the *residue*: the prompt states what the local
layers already extracted, so the model neither re-guesses a date nor
contradicts one, and anything it returns is merged **under** the local
extraction. A regex that resolved "tomorrow" exactly is not improved by a
model's opinion of it.

---

## 8. The reasoning block

The conversational model is an R1 distillation, and its own chat template —
read out of the GGUF, not guessed — ends every prompt with:

```
<|Assistant|><think>\n
```

So the model is *already inside* a reasoning block before it writes a token.
A measured 160-token reply was 160 tokens of deliberation with the answer never
reached:

> "Okay, so I'm trying to figure out how to break a big project into smaller
> tasks. I've heard people talk about time blocks and milestones, but I'm not
> exactly sure how to apply that. Let me think through this step by step…"

`chat_prompts.build_raw_prompt` therefore formats the prompt itself and closes
the block immediately — `<think>\n</think>\n\n` — so generation starts at the
answer. `/no_think` remains as a hint and `strip_reasoning` as a backstop, but
the pre-closed block is the mechanism. Reproducing a template by hand is
normally a mistake; the reason it is right here is that the template is not
wrong, it is built for a workload STC does not have.

---

## 9. Acting

The Chatbot reaches actions through **one** callable:

```python
ChatService(..., executor=router.handle_intent)
```

It holds no dispatcher, no handler table and no Windows layer, and
`tests/test_architecture.py` fails the build if it imports one. So a
chat-originated action runs the validator, the confirmation rule and the
history row exactly as the Assistant's does — or it does not happen.

Consequences, all tested against a real database in `tests/test_chat_actions.py`:

* CRUD across tasks, projects, notes and events from plain sentences;
* Windows actions, navigation and web search reach their existing handlers;
* **destructive actions always ask.** The Chatbot can delete; it cannot delete
  without being told twice, whatever its confidence;
* every execution is recorded in command history exactly once;
* an executor that raises becomes a sentence, never a traceback and never a
  claim that it worked.

---

## 10. Retrieval, not invention

`stc/services/retrieval_service.py`. "What should I work on next?" is a
question about the database, not a question for a language model.

Ranking is stated rather than learned: overdue first, then soonest due, then
priority. A recommendation the user can predict is one they can disagree with,
and "the model thought so" is not a reason.

When the model *is* involved — open-ended advice — it gets a `Brief`: at most
six items per category, prose-shaped facts, no rows, no ids, no column names.
A brief that grew with the user's workload would push the conversation out of
its window exactly when they had most to talk about.

---

## 11. Conversation state

Bounded and never persisted:

| Bound | Value | Purpose |
|---|---|---|
| `MAX_HISTORY_EXCHANGES` | 12 | what the page can show |
| `ChatConfig.history_turns` | 6 | what the model is given |
| `chat_prompts.fit_history` | whatever fits | drops the **oldest** exchanges |

The third matters most. llama.cpp does not complain when a prompt overflows —
it discards the front, which is the system prompt describing what STC can do.
`fit_history` drops whole exchanges from the oldest end instead.

A lightweight `Topic` carries the last action and its target into the next
system prompt, which is what makes follow-ups work. Nothing reaches SQLite,
nothing reaches the lifecycle log, and nothing survives a restart.

---

## 12. Questions are not commands

"How should I break a big project into smaller tasks?" contains a verb and two
object nouns, and the compositional matcher duly read it as `LIST_TASKS`.

`QUESTION_OPENERS` is a small list of openings that only ever introduce a
request for explanation. It is deliberately *not* "ends with a question mark":
"could you open Chrome?" is a question mark attached to an instruction, and
treating punctuation as intent would break every polite command.

---

## 13. No model is named in the interface

Unchanged and still enforced: `test_qml_never_names_a_model` scans every
`.qml` file, and `ModelManager.status()` — the only model state crossing into
QML — carries a role, a state and a memory figure. The Chatbot page's badges
say *how much work an answer cost* ("From your data", "Done", "Thought about
it"), never which model produced it.

---

## 14. Installing the conversational model

```powershell
python scripts/fetch_model.py --chat      # ~1.0 GB, resumable
```

Verified on the baseline machine: loads in 3.0 s, 2048-token window, ~9.7
tokens/second, peak 1738 MB with a conversation in flight, 65 MB after unload.

Without it the Chatbot still runs commands, answers questions about your data
and offers recommendations from the ranking rules — only open-ended
conversation needs it, and the page says so rather than failing.
