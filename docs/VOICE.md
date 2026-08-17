# Voice Boundary

Audio never leaves the machine. Recognition runs locally; spoken replies use
the Windows speech engine already present on the system.

---

## 1. The boundary

`stc/voice/` turns **sound into text** and **text into sound**. That is all.
It has no idea what a task is, never calls a service, and never decides that
something should happen.

```
microphone → Recognizer → transcript → VoiceService → CommandRouter → …
```

Recognised text enters the command pipeline **exactly like typed text**, and
passes through the same validator. Speaking a command grants no privilege — if
anything it grants less, since `CHANGE_SETTING` cannot originate from the model
that interprets ambiguous speech.

`VoiceService` deliberately does not import the router. It forwards transcripts
to a sink the application supplies at startup, so voice is testable with a stub
and the router knows nothing about audio.

---

## 2. Engine

**Vosk** (`pip install "smart-titan-controls[voice]"`).

| Property | Value |
|---|---|
| Model | `vosk-model-small-en-us-0.15` |
| Size | ~50 MB |
| Sample rate | 16 kHz mono PCM |
| Licence | Apache-2.0 |
| Network | none, ever |

Chosen because it is fully offline, permissively licensed, needs no GPU, and is
an order of magnitude smaller than the SLM — which is what makes always-on
listening viable on an 8 GB machine.

Rejected: any cloud speech API (violates the local-only rule) and Porcupine
wake-word (commercial licensing beyond personal use).

Capture: `sounddevice` `RawInputStream`, 4000-frame blocks (~250 ms) — large
enough that wake-ups stay rare, small enough that push-to-talk feels immediate.

Output: `pyttsx3` over Windows SAPI5. No model, no download, already installed.

Both imports are deferred, so STC runs normally when the voice extra was never
installed.

---

## 3. States

```
IDLE → LISTENING → (final transcript) → IDLE
```

Plus `UNAVAILABLE` (model or library absent) and `ERROR`.

With the wake word enabled, capture runs continuously but **transcripts are
discarded until the wake word appears**. The audio buffer is small and is never
written to disk. After a final transcript the wake word is required again.

Wake word: `titan` (configurable). Push-to-talk: `Ctrl+Alt+Space`.

---

## 4. Normalization

Speech and typing produce different noise, so both are normalised into one
canonical form before routing — which is why the deterministic resolver's
patterns only have to be written once, and why most spoken commands never wake
the model.

`stc/commands/normalizer.py` handles filler words ("um", "uh", "like"),
recogniser mangling ("to do" → "todo", "high priority" → "high-priority"),
spoken numbers, relative dates ("tomorrow", "next friday", "in 3 days"), times
("at 5 pm", "at half past" → `HH:MM`), and leading wake words and politeness.

Normalization is **lexical only**. It never decides what a command means.

One judgement call worth naming: "at 5" with no am/pm resolves to **17:00**.
In a workday assistant the afternoon is far more likely, and it applies only
when no meridiem was spoken at all.

`resolve_relative_date()` returns `None` when a phrase carries no date — never
"today". Guessing a date the user did not say is how a task silently lands on
the wrong day.

---

## 5. Privacy

* No audio is written to disk, ever.
* No audio or transcript leaves the process.
* Transcripts are stored only as `command_history.raw_input`, in the local
  database, alongside typed commands.
* The microphone opens only while listening and is released on stop.
* Voice is **off by default** (`voice.enabled = false`); the user turns it on.
* When the speech model is not installed, the voice control is **hidden**, not
  disabled — a permanently dead control is noise.

---

## 6. Installation

The Vosk model is not shipped and not downloaded automatically. Fetch it
explicitly:

```powershell
pip install vosk sounddevice pyttsx3
python scripts/fetch_voice_model.py          # ~40 MB, Apache-2.0
python scripts/fetch_voice_model.py --check  # report what is installed
```

That script and `fetch_model.py` are the only code in the project that touches
the network, and both exist so the download is a decision rather than something
the application does on first launch. It reads `VoiceConfig.model_id`, so the
model it fetches and the model STC looks for cannot drift apart. Placing the
directory at `models/vosk-model-small-en-us-0.15/` by hand works equally well.

In a **packaged install** that path is under the user's profile —
`%LOCALAPPDATA%\SmartTitanControls\modelsosk-model-small-en-us-0.15\` — and
the Settings page prints the exact directory, because "run pip install" is
useless advice to someone who ran an installer.

**Runtime status.** `vosk`, `sounddevice` and `pyttsx3` are installed and
verified, and all three are bundled into the packaged build along with
`libvosk.dll` and PortAudio. Everything from transcript to database is tested
(`tests/`, plus the voice runtime harness): wake-word gating, partial versus
final transcripts, the sink into the command pipeline, graceful failure when
the model is absent, and SAPI5 spoken replies. The one step **not** yet
exercised on real audio is transcription itself, because the acoustic model
above is not present on this machine.

---

## 7. UI

**No voice interface was supplied in `design/`.** The interface below is
therefore extrapolated — but its form is *chosen from the supplied design*
rather than invented.

### The docked pill

Both the Projects Hub and Operations Center markup contain a docked,
pill-shaped, backdrop-blurred bar pinned to bottom-centre:

```
class="docked fixed bottom-4 left-1/2 -translate-x-1/2 w-fit rounded-full
       px-lg bg-surface/90 backdrop-blur-md border border-outline-variant/30
       shadow-2xl"
```

`VoiceOverlay.qml` reuses that exact component language: pill radius,
translucent surface, hairline border, level-3 shadow, bottom-centred.

**Why a docked bar rather than a modal.** Dictation happens *while looking at a
page*. A scrim would hide the very content the user is talking about, and
"delete the budget task" is far safer to confirm when the list is still visible
behind the prompt.

### States

| State | Shows |
|---|---|
| `idle` | Hidden |
| `listening` | Mic glyph with a breathing halo, "Listening…", live partial transcript |
| `working` | Ellipsis glyph, "Working…" (the model may be loading) |
| `confirming` | Amber glyph, the question, and Cancel / Confirm buttons |

The **partial transcript is rendered muted** while provisional. The recogniser
revises text as it hears more; showing an in-progress guess as settled makes
every correction look like a bug.

The toast layer lifts above the overlay when both are visible, so a reply never
covers a confirmation.

### Spoken confirmation

A destructive command spoken aloud must be confirmable aloud. That required an
addition to the vocabulary:

* `Action.CONFIRM`, matched deterministically from an **exact whole utterance**
  — "yes", "confirm", "go ahead", "do it". A loose match would let "yes, and
  also delete the other one" approve something the user was still describing.
* `CONFIRM` is **`model_allowed=False`**. It is what authorises a destructive
  action, so it may only come from an exact deterministic phrase or the
  confirmation dialog. If the model could emit it, an ambiguous sentence could
  approve a deletion.
* The `CONFIRM` handler only *reports* approval. Applying it is the bridge's
  job — it re-runs the command it was holding, passing `confirmed` as an
  argument outside the entity dict.

Voice and typing share **one** pending-confirmation slot, held by
`CommandBridge`. "Delete the task" spoken, then "yes" spoken, resolves
correctly; so does "yes" typed after a spoken command.

Keyboard equivalents (`↵` / `Esc`) exist so the flow is never voice-only.

### Still undesigned

Audio level metering, a barge-in gesture, and multi-turn slot filling ("which
task?" → answer → continue) are not built. The last is the most valuable next
step for voice.

---

## 8. Spoken replies

A command that arrived by voice gets its reply read aloud; a typed one does
not. Reading every typed confirmation aloud would be intrusive, and staying
silent after a voice command would be broken. `CommandBridge` tracks the
originating input mode and emits `spokenReplyRequested` only for the former.

Speech is queued onto the IO worker, because `pyttsx3` blocks until the phrase
finishes and the transcript arrives on the audio capture thread.

> **Known limitation.** STC does not currently mute the microphone while
> speaking, so with the wake word disabled it can hear its own reply. Wake-word
> mode is unaffected. Gating capture during playback is the fix.

## 9. Failure behaviour

Speech is **best-effort**. If the engine is missing or busy, the reply is still
shown on screen. A failure to speak never fails a command.

Capture errors set `ERROR`, release the microphone, and surface a plain message.
Voice failing never blocks typed input.
