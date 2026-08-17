# Command Architecture

Every action in STC — typed, spoken, or clicked — travels the same path.

```
  user input (text / voice / UI)
        │
        ▼
  normalizer          lexical cleanup only; decides nothing
        │
        ▼
  CommandRouter
        │
        ├─► DeterministicResolver ──► Intent          ← the fast path
        │        │ abstains
        │        ▼
        └─► IntelligenceService ────► Intent          ← only when needed
                                        │
                                        ▼
                                  IntentValidator     ← THE GATE
                                        │
                                        ▼
                                  ValidatedIntent
                                        │
                                        ▼
                                  CommandDispatcher
                                        │
                                        ▼
                                      handler
                                        │
                                        ▼
                                      Service
                                        │
                                        ▼
                                  CommandResult
                                        │
                              ┌─────────┴─────────┐
                              ▼                   ▼
                     ResponseComposer      command_history
                              │
                              ▼
                             QML
```

---

## 1. Two guarantees

**The vocabulary is closed.** `Action` is an enum. `parse_action()` maps any
unrecognised text to `Action.UNKNOWN`, and `UNKNOWN` has no spec, no handler,
and is rejected by the validator. There is no code path that constructs an
action outside the enum.

**The model never executes.** `stc.intelligence` produces an `Intent` — a
dataclass — and stops. It has no reference to any service, no tool registry,
and no callback into application code. `IntelligenceService`'s entire surface
is `is_available()`, `interpret()`, and lifecycle methods.

---

## 2. Deterministic-first

The resolver handles what it can with ordered regular expressions. It is
faster, predictable, testable, and works when no model is installed at all.

**The resolver abstains rather than guesses.** Returning `None` is a normal
outcome and the signal to escalate. A guessing resolver would be worse than no
resolver, because a wrong deterministic answer never gets a second opinion.

Rule order is part of the design. `NAVIGATE` is tried before `OPEN_APPLICATION`
so "open settings" opens the Settings page rather than hunting for a program
called "settings".

`tests/test_command_pipeline.py` asserts that a list of common phrases resolves
**without** escalating. If one starts escalating, inference cost has silently
gone up and the test fails.

The escalation rate is also measurable at runtime:
`CommandHistoryRepository.accuracy_by_source()` tallies outcomes by
`deterministic` / `model` / `ui`. A rising model share means resolver patterns
are missing.

---

## 3. The vocabulary

35 dispatchable actions. Each carries a spec: required entities, optional
entities, risk level, whether confirmation is needed, and whether the model may
originate it.

| Group | Actions |
|---|---|
| Tasks | `CREATE_TASK` `UPDATE_TASK` `DELETE_TASK` `COMPLETE_TASK` `LIST_TASKS` `SCHEDULE_TASK` |
| Projects | `CREATE_PROJECT` `UPDATE_PROJECT` `DELETE_PROJECT` `LIST_PROJECTS` |
| Notes | `CREATE_NOTE` |
| Windows | `OPEN_APPLICATION` `CLOSE_APPLICATION` `OPEN_FOLDER` `OPEN_FILE` `OPEN_URL` `WEB_SEARCH` |
| Application | `NAVIGATE` `SEARCH` `CHANGE_SETTING` |
| Conversational | `ASSISTANT_ACTIVATED` `CONFIRM` `CANCEL` |
| Sentinel | `UNKNOWN` — never dispatchable |

### Risk levels

| Level | Meaning | Consequence |
|---|---|---|
| `SAFE` | Read-only or in-app | Runs immediately |
| `MODIFYING` | Changes stored data | Reversible; logged to activity |
| `EXTERNAL` | Leaves the app | Target must pass safety checks and resolve through an allow-list |
| `DESTRUCTIVE` | Irreversible | **Requires explicit user confirmation** |

Two actions are marked `model_allowed=False`:

* **`CHANGE_SETTING`** — the model may not reconfigure the application,
  however confident it is, including turning off the very permissions that
  constrain it.
* **`CONFIRM`** — this is what authorises a destructive action. It is matched
  only from an *exact whole utterance* ("yes", "confirm", "go ahead") or issued
  by the confirmation dialog. A loose match would let "yes, and also delete the
  other one" approve something the user was still describing.

The `CONFIRM` handler only *reports* approval; applying it is the bridge's job,
which re-runs the held command with `confirmed` passed as an argument.

---

## 4. The validator

`IntentValidator` is the single enforcement point. In order:

1. **Closed vocabulary** — `UNKNOWN` and anything unspecced is rejected.
2. **Source permission** — a model-sourced action outside `MODEL_ALLOWED` is
   rejected.
3. **Confidence floor** — model intents below 0.45 are treated as "didn't
   understand". Asking again costs a second; acting on a coin-flip costs trust.
4. **Entity pruning** — keys outside the action's declared set are *dropped*.
   A hallucinated `{"command": "rm -rf /"}` never reaches a handler. Keys in
   `UI_ONLY_ENTITIES` are dropped as well unless the intent came from the UI —
   see below.
5. **Coercion** — dates to `YYYY-MM-DD`, times to `HH:MM`, priorities and
   statuses to their enums, text trimmed and length-capped. A value that cannot
   be made valid becomes `None` and is then reported as missing.
6. **Required entities** — missing ones produce `NEEDS_INPUT` and a specific
   question, never a guessed value.
7. **External target safety** — see below.

### Target safety

* **URL schemes**: only `http` and `https`. Scheme detection matches any
  RFC 3986 prefix, not just `://` — otherwise `javascript:alert(1)` (which has
  no authority) would be prefixed into a plausible-looking `https://` URL.
  This was a real hole, caught by a test.
* **Shell metacharacters** `; & | \` $ < >` and NUL are refused in any
  **target**. STC never invokes a shell, but this is cheap defence in depth.
* **Paths**: UNC (`\\server\share`) refused; `System32`, `SysWOW64`,
  `$Recycle.Bin` and `System Volume Information` refused.
* **A web-search query is screened differently, and deliberately so.** The
  metacharacter rule used to apply to it and was wrong: `launcher.web_search`
  runs the term through `quote_plus` before it becomes part of a URL, so every
  one of those characters leaves as a percent-escape and the term is never
  interpolated into anything. The screen was only ever rejecting ordinary
  English — "cats & dogs", "a < b", "c++ <algorithm>". Queries now refuse
  **control characters** instead, which cannot survive into a URL and are never
  typed on purpose. Same reasoning as the URL screen one bullet up.

### Some entities only a real UI call site may supply

`UI_ONLY_ENTITIES` is the generalisation of the `confirmed` rule below: an
entity naming a *machine* fact the user picked off a list they were looking at,
which nothing said in a sentence could legitimately mean.

`pid` on `CLOSE_APPLICATION` is the case that motivated it. Closing by name
refuses when several windows match, which is right for a spoken command and
useless for a list the user is pointing at — the Applications page knows which
of three Chrome windows was clicked. Declared on the spec so the page can send
it; dropped by the validator for every other source, so a model asked to close
Chrome cannot invent a number that names somebody's unsaved work. A malformed
value is dropped rather than guessed at, which falls back to matching by name.

### Confirmation cannot be forged

`ValidatedIntent.confirmed` lives **outside** `entities` and is passed as an
argument from the UI's confirmation dialog or from a deterministic `CONFIRM`. Since it is not a declared entity,
the pruning step strips any `_confirmed` key an interpretation layer might
produce. A model cannot self-authorise a deletion. There is a test for exactly
this.

---

## 5. Missing information

A recognised intent with missing entities returns `NEEDS_INPUT` plus the list
of what's absent, and the router phrases a specific question:

| Missing | Question |
|---|---|
| `title` | "What should I call it?" |
| `task` | "Which task?" |
| `date` | "For when?" |
| `target` | "What should I open?" |

The UI prompts for exactly that. Nothing is invented — a task must never
silently land on a day the user did not name.

---

## 6. Ambiguity

Services resolve names to entities, and **surface ambiguity instead of picking
one**. `ProjectService.resolve()` and `TaskService.resolve()` raise with the
candidates listed ("Several tasks match "report": …. Which one?") when more
than one matches. Completing or deleting the wrong item is a real cost;
asking is cheap.

---

## 7. Results

Every run returns a `CommandResult`:

| Status | Meaning |
|---|---|
| `ok` | It happened |
| `needs_input` | Understood, but incomplete |
| `rejected` | Refused by the validator or awaiting confirmation |
| `failed` | Attempted and failed |

QML sees one shape via `to_dict()`. Handlers never format prose for the common
cases — they leave `message` empty and `ResponseComposer` phrases it.

Two fields the envelope carries for the UI's benefit, on every outcome
including refusals:

* **`data.source`** — `deterministic`, `model` or `ui`. The Assistant page
  badges it, because "handled locally, no model involved" is the claim the
  deterministic-first design exists to make and the user should be able to
  watch it hold.
* **`requestId`** — the token `Commands.submit`/`runAction` returned to the
  caller. `resultReady` is a *broadcast*: a page that submits and then renders
  the next result it sees will render a voice command's answer, or the other
  panel's. Every submission resolves exactly once, so a caller can safely leave
  its loading state on until its own token comes back — including when the
  pipeline itself raised, and including the `CONFIRM`/`CANCEL` paths that
  return early.

---

## 8. UI-issued commands are not privileged

A button click builds `Intent.from_ui(...)` and goes through the **same**
validator. There is no bypass. That is why every mutation, whatever its origin,
is validated once, logged to activity once, and recorded in command history
once.

---

## 9. Adding an action

1. Add the member to `Action`.
2. Add its `ActionSpec` to `SPECS` — entities, risk, confirmation, whether the
   model may emit it.
3. Add a handler in `build_handlers()`.
4. Add resolver rules if it has a natural phrasing.
5. Add a pipeline test.

Skip step 3 and `dispatcher.verify_coverage()` aborts startup with the missing
action named. The prompt's action catalogue is generated from `MODEL_ALLOWED`,
so it cannot drift from what the validator accepts.
