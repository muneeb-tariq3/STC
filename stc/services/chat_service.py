"""The Chatbot: conversation, recommendation, and action.

The Chatbot talks *and* acts. It answers questions, explains, suggests, and
carries out any registered STC action — through the same validator and the same
dispatcher as everything else. There is no second implementation of anything it
does, and no privileged path: an action it originates is checked exactly as
hard as one the Assistant originates, and harder than one a button issues.

The order of work is the whole design, because the expensive step is last:

    message
      → normalize                     (microseconds)
      → deterministic retrieval       "what's due today" answers itself
      → NLP pipeline, layers 1-4      verb, object, slots, dates, typos
      → decision from confidence + risk
          EXECUTE  → validator → dispatcher → service → short confirmation
          CLARIFY  → one question, or the model if it can settle it
          REFUSE   → conversation
      → model, only if nothing above settled it     (15-40 s)

On the baseline machine an escalation costs fifteen seconds and 1.7 GB; a
layer-2 match costs a fifth of a millisecond and nothing. So the model is asked
about the residue, not the request, and most turns never reach it.

**What the model may do is bounded by construction.** It never receives a
service, a repository or a callable. Its only structured output is an action
name from a closed list plus entities, and that goes to `IntentValidator`
before anything happens. Free-form text can become a *reply*; it cannot become
an execution.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Protocol

from stc.commands.intent import Intent
from stc.commands.vocabulary import SPECS, Action
from stc.core.config import ChatConfig
from stc.core.errors import IntelligenceError, ResourceExhaustedError, StcError
from stc.core.logging_setup import get_logger
from stc.core.result import CommandResult, ResultStatus
from stc.intelligence.chat_prompts import (
    build_raw_prompt,
    clip,
    fit_history,
    strip_reasoning,
)
from stc.intelligence.chat_schema import build_action_prompt, parse_action_output
from stc.intelligence.context_budget import count_tokens
from stc.intelligence.model_manager import ModelManager
from stc.intelligence.model_registry import TITAN_PERSONAS
from stc.intelligence.runtime import GenerationRequest
from stc.nlp.pipeline import Decision, Layer, NlpPipeline, Resolution
from stc.nlp.text import normalize
from stc.services.retrieval_service import RetrievalService

_log = get_logger("services.chat")

MAX_HISTORY_EXCHANGES = 12
"""Turns retained in memory, independent of what fits in a prompt. Larger than
`ChatConfig.history_turns` so the page can show more than the model is given —
scrolling back is free, and prompt tokens are not."""

UNAVAILABLE_REPLY = (
    "I can't hold a conversation right now — the language file isn't "
    "installed. Commands still work: try “add a task to call the supplier "
    "tomorrow”."
)

CODE_FENCE = "```"

# Varied on purpose rather than one static sentence -- a request Titan Fast
# cannot honour still deserves an answer shaped like a reply, not a lookup
# into a single canned refusal (see PART 1 §17). Picked by conversation
# length rather than at random, so the same test conversation is reproducible
# and two consecutive declines in one session do not repeat a sentence.
CODE_DECLINED_REPLIES = (
    "Titan Fast keeps things quick and doesn't write code — switch to Titan "
    "Ultra above and I'll take a proper run at it.",
    "That one needs Titan Ultra. Fast is tuned for speed, not correctness on "
    "code — flip the switch up top and ask again.",
    "I'd rather not guess at code on Fast. Switch to Titan Ultra and I'll "
    "give it a real attempt instead of a fast, unreliable one.",
)


class ActionExecutor(Protocol):
    """How the Chatbot runs an action.

    A callable rather than an import, and that is a layering decision with a
    practical consequence: this service cannot reach the dispatcher, so it
    cannot grow a shortcut around the validator. `stc.app` binds this to
    `CommandRouter.handle_intent`, which is the same entry point the Assistant
    uses.
    """

    def __call__(self, intent: Intent, *, confirmed: bool = False) -> CommandResult: ...


# Questions with an exact answer in the database. Matched before anything else,
# because spending an inference to count rows would be absurd.
RETRIEVAL_TOPICS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("next", ("what should i work on", "what next", "what should i do",
              "where should i start", "what is next", "whats next")),
    ("overdue", ("overdue", "late", "behind on", "past due")),
    ("today", ("due today", "today's tasks", "todays tasks", "on today",
               "happening today", "my day")),
    ("upcoming", ("this week", "coming up", "next week", "upcoming")),
    ("tasks", ("what tasks", "my tasks", "open tasks", "pending tasks",
               "outstanding", "still to do", "task list")),
    ("projects", ("what projects", "my projects", "active projects",
                  "project list")),
    ("summary", ("how am i doing", "give me a summary", "overview",
                 "where am i", "status report")),
)

# Phrasings that ask for advice about the user's own work. These do reach the
# model, but with a factual brief attached so the advice is about their actual
# list rather than a generic one.
QUESTION_OPENERS = (
    "how do ", "how does ", "how should ", "how can ", "how would ", "how is ",
    "why ", "what is ", "what's ", "whats ", "what does ", "what are the ",
    "explain ", "tell me about ", "describe ", "can you explain",
    "what do you think", "is it better", "should i ",
)
"""Openings that only ever introduce a request for explanation.

Not "ends with a question mark": "could you open Chrome?" is a question mark
attached to an instruction, and treating punctuation as intent would break
every polite command."""

ADVICE_MARKERS = (
    "how should i", "what is a good way", "whats a good way", "any advice",
    "recommend", "suggestion", "suggest", "how do i organise", "how do i organize",
    "help me plan", "prioritise", "prioritize", "better way",
)


@dataclass(slots=True)
class Handoff:
    """An action the Chatbot recognised but did not run.

    Produced when confidence is short of the bar for the action's risk. The
    user presses a button; STC does not decide for them.
    """

    action: str
    text: str
    summary: str
    confidence: float = 0.0
    entities: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action, "text": self.text, "summary": self.summary,
            "confidence": round(self.confidence, 3), "entities": self.entities,
        }


@dataclass(slots=True)
class ChatReply:
    """One answer, and whatever it did."""

    text: str
    handoff: Handoff | None = None
    duration_ms: int = 0
    truncated: bool = False
    error: str = ""
    used_model: bool = False
    source: str = "conversation"
    """Where the answer came from: retrieval, nlp, action, model, conversation.
    Shown as a small badge, and the whole deterministic-first claim is only
    checkable because it is reported."""

    action: str = ""
    result: dict[str, Any] | None = None
    confidence: float = 0.0
    corrections: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "handoff": self.handoff.to_dict() if self.handoff else None,
            "durationMs": self.duration_ms,
            "truncated": self.truncated,
            "error": self.error,
            "ok": not self.error,
            "usedModel": self.used_model,
            "source": self.source,
            "action": self.action,
            "result": self.result,
            "confidence": round(self.confidence, 3),
            "corrections": self.corrections,
        }


@dataclass(slots=True)
class Topic:
    """Lightweight conversation state. Bounded, and never persisted."""

    subject: str = ""
    last_action: str = ""
    last_result: str = ""
    last_target: str = ""

    def describe(self) -> str:
        parts = []
        if self.last_action:
            parts.append(f"Last action: {self.last_action}")
        if self.last_target:
            parts.append(f"about “{self.last_target}”")
        return " ".join(parts)


class ChatService:
    """Talks, retrieves, recommends, and acts — in that order of preference."""

    def __init__(
        self,
        manager: ModelManager,
        config: ChatConfig,
        pipeline: NlpPipeline | None = None,
        retrieval: RetrievalService | None = None,
        executor: ActionExecutor | None = None,
        user_name: str = "",
    ) -> None:
        self._manager = manager
        self._config = config
        self._pipeline = pipeline or NlpPipeline()
        self._retrieval = retrieval
        self._execute = executor
        self._user_name = user_name
        self._lock = threading.RLock()
        self._history: list[tuple[str, str]] = []
        self._topic = Topic()
        self._pending: Handoff | None = None

    # --- availability --------------------------------------------------------

    def is_available(self) -> bool:
        """Whether the *model* could run. The service works regardless."""
        return self._config.enabled and self._manager.is_available()

    @property
    def can_execute(self) -> bool:
        return self._execute is not None

    def status(self) -> dict[str, Any]:
        from stc.nlp.fuzzy import backend

        return {
            **self._manager.status(),
            "historyLength": len(self._history),
            "canExecute": self.can_execute,
            "matcher": backend(),
            "persona": self._manager.descriptor.persona,
            "supportsCode": self._manager.descriptor.supports_code,
        }

    # --- persona ---------------------------------------------------------------

    def persona(self) -> str:
        """Which of Titan Fast / Titan Ultra is about to answer."""
        return self._manager.descriptor.persona or "fast"

    def set_persona(self, persona: str) -> bool:
        """Switch which model answers as Titan.

        Refused mid-generation, exactly as any other model change is --
        `ModelManager.switch` is what actually enforces that. Conversation
        history is kept: both personas share the same prompt shape, so a
        switch mid-conversation loses nothing a user would notice, and
        clearing it on every switch would make trying Ultra for one hard
        question cost the whole conversation.
        """
        model_id = TITAN_PERSONAS.get(persona)
        if model_id is None:
            return False
        return self._manager.switch(model_id)

    # --- the one entry point -------------------------------------------------

    def reply(self, message: str, *, confirmed: bool = False) -> ChatReply:
        """Answer, or act, or ask. Blocking; always on a worker thread."""
        started = datetime.now()
        text = clip(message)
        if not text:
            return ChatReply(text="", error="empty message")

        if confirmed:
            # Always handled here, including when nothing is pending. Falling
            # through would send a bare "yes" down the ordinary path, where it
            # resolves to the CONFIRM action and executes -- answering a
            # question nobody asked with "Done".
            return self._run_pending(started)

        prepared = normalize(text, drop_fillers=False)
        lowered = prepared.plain.lower()

        # --- deterministic retrieval -----------------------------------------
        answer = self._retrieve(lowered)
        if answer:
            self._remember(text, answer)
            return self._finish(
                ChatReply(text=answer, source="retrieval"), started
            )

        # --- questions are not commands ---------------------------------------
        # "How should I break a big project into smaller tasks?" contains a
        # verb and two object nouns, and the compositional matcher duly read
        # it as LIST_TASKS. It is a request for advice, and the words that
        # make it one are recognisable without a model. Retrieval has already
        # had its turn above, so anything still interrogative here is asking
        # to be *told* something rather than to have something done.
        if self._is_question(lowered):
            return self._converse(text, prepared.plain, started)

        # --- the NLP pipeline -------------------------------------------------
        resolution = self._pipeline.resolve(text)
        decision = resolution.decision()

        if resolution.resolved and decision is Decision.EXECUTE:
            return self._act(resolution, text, started)

        if resolution.resolved and decision is Decision.CLARIFY:
            settled = self._settle_with_model(resolution, text)
            if settled is not None:
                if settled.decision() is Decision.EXECUTE:
                    return self._act(settled, text, started, used_model=True)
                resolution = settled
            return self._offer(resolution, text, started)

        # --- conversation ------------------------------------------------------
        return self._converse(text, prepared.plain, started)

    # --- retrieval -----------------------------------------------------------

    def _retrieve(self, lowered: str) -> str:
        """Answer from the database when the question has an exact answer."""
        if self._retrieval is None:
            return ""
        for topic, markers in RETRIEVAL_TOPICS:
            if any(marker in lowered for marker in markers):
                answer = self._retrieval.answer_directly(topic)
                if answer:
                    self._topic.subject = topic
                    return answer
        return ""

    # --- acting --------------------------------------------------------------

    def _act(
        self,
        resolution: Resolution,
        original: str,
        started: datetime,
        *,
        used_model: bool = False,
    ) -> ChatReply:
        """Run the action through the ordinary pipeline.

        Nothing is special-cased here. `handle_intent` is the router's own
        entry point: the validator prunes undeclared entities, applies the
        model-confidence floor, and refuses destructive actions that were not
        confirmed. A refusal comes back as a `CommandResult`, which is turned
        into a sentence rather than an error.
        """
        if self._execute is None:
            return self._offer(resolution, original, started)

        intent = resolution.to_intent()
        try:
            result = self._execute(intent, confirmed=False)
        except StcError as exc:
            _log.info("Chat action refused: %s", exc.detail or exc.user_message)
            return self._finish(
                ChatReply(
                    text=exc.user_message, error="rejected", source="action",
                    action=resolution.action.value,
                ),
                started,
            )
        except Exception:
            _log.exception("Chat action raised")
            return self._finish(
                ChatReply(
                    text="Something went wrong carrying that out.",
                    error="failed", source="action",
                    action=resolution.action.value,
                ),
                started,
            )

        if result.error_code == "CONFIRMATION_REQUIRED":
            # Destructive and unconfirmed. The Chatbot asks; it does not
            # decide. The pending action is held so a "yes" resolves it.
            self._pending = self._handoff_for(resolution, original)
            return self._finish(
                ChatReply(
                    text=result.message or "That one needs a yes from you first.",
                    handoff=self._pending,
                    source="action",
                    action=resolution.action.value,
                    confidence=resolution.confidence,
                ),
                started,
            )

        text = self._narrate(result, resolution)
        self._remember(original, text)
        self._topic.last_action = resolution.action.value
        self._topic.last_result = result.status.value
        self._topic.last_target = str(
            resolution.entities.get("title")
            or resolution.entities.get("name")
            or resolution.entities.get("target")
            or ""
        )
        return self._finish(
            ChatReply(
                text=text,
                source="action",
                action=resolution.action.value,
                result=result.to_dict(),
                confidence=resolution.confidence,
                used_model=used_model,
                corrections=resolution.corrections,
                error="" if result.ok else result.status.value,
            ),
            started,
        )

    def _run_pending(self, started: datetime) -> ChatReply:
        """Carry out the action the user has just confirmed."""
        pending, self._pending = self._pending, None
        if pending is None or self._execute is None:
            return self._finish(
                ChatReply(text="There's nothing waiting to be confirmed."), started
            )

        intent = Intent(
            action=Action(pending.action),
            entities=dict(pending.entities),
            confidence=pending.confidence,
            raw_input=pending.text,
        )
        try:
            result = self._execute(intent, confirmed=True)
        except StcError as exc:
            return self._finish(
                ChatReply(text=exc.user_message, error="rejected", source="action"),
                started,
            )
        text = self._narrate(result, None)
        self._remember(pending.text, text)
        return self._finish(
            ChatReply(
                text=text, source="action", action=pending.action,
                result=result.to_dict(), error="" if result.ok else result.status.value,
            ),
            started,
        )

    def _offer(
        self, resolution: Resolution, original: str, started: datetime
    ) -> ChatReply:
        """Understood the shape but not confidently enough. Ask."""
        handoff = self._handoff_for(resolution, original)
        self._pending = handoff if resolution.resolved else None

        if resolution.clarification:
            question = resolution.clarification
        elif resolution.corrections:
            change = resolution.corrections[0]
            question = (
                f"Did you mean “{change['to']}”? I'll do it if you say yes."
            )
        else:
            question = (
                f"I think you want to {self._readable(resolution.action)} — "
                "say yes and I'll do it."
            )

        self._remember(original, question)
        return self._finish(
            ChatReply(
                text=question,
                handoff=handoff,
                source="nlp",
                action=resolution.action.value,
                confidence=resolution.confidence,
                corrections=resolution.corrections,
            ),
            started,
        )

    def _handoff_for(self, resolution: Resolution, original: str) -> Handoff | None:
        if not resolution.resolved:
            return None
        spec = SPECS.get(resolution.action)
        return Handoff(
            action=resolution.action.value,
            text=original,
            summary=spec.description if spec else "",
            confidence=resolution.confidence,
            entities=dict(resolution.entities),
        )

    # --- the model -----------------------------------------------------------

    def _settle_with_model(
        self, resolution: Resolution, original: str
    ) -> Resolution | None:
        """Ask the model to fill what the rules could not.

        Only reached when the pipeline recognised an action and fell short of
        the bar. The prompt carries what is already known, so the model is
        answering a narrow question rather than re-reading the sentence — and
        anything it returns is merged *under* the local extraction, never over
        it. A regex that resolved "tomorrow" exactly is not improved by a
        model's opinion of it.
        """
        if not self.is_available():
            return None

        prompt = build_action_prompt(
            original,
            known=resolution.entities,
            today=date.today().isoformat(),
        )
        raw = self._generate(prompt, max_tokens=160)
        if raw is None:
            return None

        output = parse_action_output(raw)
        if not output.is_action:
            return None

        merged = dict(output.entities)
        merged.update(resolution.entities)  # local wins
        confidence = max(resolution.confidence, min(output.confidence, 0.9))
        return Resolution(
            action=output.intent,
            entities=merged,
            confidence=confidence,
            layer=Layer.MODEL,
            normalized=resolution.normalized,
            raw=original,
            corrections=resolution.corrections,
        )

    def _converse(self, original: str, plain: str, started: datetime) -> ChatReply:
        """An ordinary conversational answer."""
        if not self.is_available():
            return self._finish(
                ChatReply(text=UNAVAILABLE_REPLY, error="unavailable"), started
            )

        brief = ""
        if self._retrieval is not None and self._wants_advice(plain.lower()):
            snapshot = self._retrieval.brief()
            if not snapshot.empty:
                brief = (
                    "\n\nWhat they actually have right now (use these facts, "
                    f"do not invent others):\n{snapshot.render()}"
                )

        system = self._system_prompt() + brief
        with self._lock:
            history = list(self._history)

        counter = self._manager.token_counter()
        budget = self._manager.budget()
        reserved = count_tokens(system, counter) + count_tokens(original, counter)
        fitted = fit_history(
            history, budget, reserved=reserved, counter=counter,
            max_turns=max(0, self._config.history_turns),
        )

        prompt = build_raw_prompt(system, original, fitted, suppress_thinking=True)
        raw = self._generate(prompt, max_tokens=budget.output_tokens)
        if raw is None:
            return self._finish(
                ChatReply(
                    text="I couldn't work that one out just now.",
                    error="failed",
                ),
                started,
            )

        answer = strip_reasoning(raw)
        if not answer:
            return self._finish(
                ChatReply(
                    text="I didn't get to an answer that time — try asking it "
                         "more simply.",
                    truncated=True, used_model=True,
                ),
                started,
            )

        # A capability check on the *output*, not the input: guessing from the
        # question whether it wants code is unreliable ("how do I code review
        # my project" is not a code request), while checking what the model
        # actually wrote is exact. The cost is one spent generation on a
        # decline, which is cheap next to showing unreliable code as fact.
        if not self._manager.descriptor.supports_code and CODE_FENCE in answer:
            declined = self._code_declined_reply()
            self._remember(original, declined)
            return self._finish(
                ChatReply(
                    text=declined, used_model=True, source="capability_denied",
                ),
                started,
            )

        self._remember(original, answer)
        return self._finish(
            ChatReply(text=answer, used_model=True, source="model"), started
        )

    def _code_declined_reply(self) -> str:
        """One of several phrasings, chosen by conversation length.

        Not `random`: a deterministic pick keeps a test conversation
        reproducible, and the point of varying the wording at all is to avoid
        one canned sentence appearing twice in a row -- both of which a
        length-keyed rotation gives for free.
        """
        index = len(self._history) % len(CODE_DECLINED_REPLIES)
        return CODE_DECLINED_REPLIES[index]

    def _generate(self, prompt: str, *, max_tokens: int) -> str | None:
        """One raw generation. Returns None on any failure, never raises."""
        from stc.intelligence.chat_prompts import STOP_SEQUENCES

        request = GenerationRequest(
            system_prompt="",
            user_prompt="",
            raw_prompt=prompt,
            max_tokens=max_tokens,
            temperature=self._config.temperature,
            json_only=False,
            stop=list(STOP_SEQUENCES),
        )
        try:
            return self._manager.generate(request).text
        except ResourceExhaustedError as exc:
            _log.info("Chat skipped: %s", exc.user_message)
            return None
        except IntelligenceError as exc:
            _log.warning("Chat failed: %s", exc.detail or exc.user_message)
            return None
        except Exception:
            _log.exception("Chat generation raised")
            return None

    # --- language ------------------------------------------------------------

    def _system_prompt(self) -> str:
        """The brief. Short, because every token is paid on every turn."""
        name = f" The user is called {self._user_name}." if self._user_name else ""
        context = self._topic.describe()
        recent = f"\n{context}." if context else ""
        # Steering the model away from code is cheaper and more reliable than
        # only catching it after generation (`_code_declined_reply`), which
        # still exists as the backstop for when a small model ignores this.
        code_line = (
            ""
            if self._manager.descriptor.supports_code
            else "\nYou do not write code. If asked to, say the person should "
                 "switch to Titan Ultra for that, in your own words."
        )
        return (
            "You are Titan, the assistant inside Titan Controls -- a private "
            "productivity app running on the user's own Windows computer. "
            "Nothing leaves their machine."
            f"{name}\n"
            "It manages tasks, projects, a calendar, notes, saved links, and "
            "can open or close Windows applications and run web searches. You "
            "can carry those out when asked — the app runs them for you.\n"
            "Answer in plain language and keep it short: two or three "
            "sentences, or a brief list. Do not greet the user again "
            "mid-conversation. Do not invent features or data."
            f"{code_line}"
            f"{recent}"
        )

    @staticmethod
    def _wants_advice(lowered: str) -> bool:
        return any(marker in lowered for marker in ADVICE_MARKERS)

    @classmethod
    def _is_question(cls, lowered: str) -> bool:
        """Is this asking to be told something, rather than to have something done?

        Deliberately narrow. "Could you open Chrome" is interrogative and is
        plainly a command, so the test is not "does it end in a question
        mark" -- it is a small list of openings that only ever introduce a
        request for explanation or advice.
        """
        stripped = lowered.strip()
        return cls._wants_advice(stripped) or stripped.startswith(QUESTION_OPENERS)

    def _narrate(self, result: CommandResult, resolution: Resolution | None) -> str:
        """Turn a CommandResult into something a person would say.

        The service already composed a message; this adds nothing when that
        message is good, and supplies one when it is empty. Generating a
        confirmation with the model would double the cost of every action for
        a sentence STC already knows.
        """
        if result.message:
            return result.message
        if result.status is ResultStatus.OK and resolution is not None:
            return f"Done — {self._readable(resolution.action)}."
        return "Done." if result.ok else "That didn't work."

    @staticmethod
    def _readable(action: Action) -> str:
        return action.value.lower().replace("_", " ")

    # --- history -------------------------------------------------------------

    def history(self) -> list[dict[str, str]]:
        with self._lock:
            return [
                {"user": user, "assistant": assistant}
                for user, assistant in self._history
            ]

    def clear(self) -> None:
        with self._lock:
            self._history.clear()
        self._topic = Topic()
        self._pending = None

    def _remember(self, user_text: str, assistant_text: str) -> None:
        with self._lock:
            self._history.append((user_text, assistant_text))
            del self._history[:-MAX_HISTORY_EXCHANGES]

    def _finish(self, reply: ChatReply, started: datetime) -> ChatReply:
        reply.duration_ms = int((datetime.now() - started).total_seconds() * 1000)
        return reply

    # --- used by the bridge --------------------------------------------------

    def preview(self, message: str) -> dict[str, Any]:
        """What the local layers make of a message, without running anything.

        Deterministic and model-free, so the UI may call it as the user types.
        """
        resolution = self._pipeline.resolve(message or "")
        return resolution.to_dict()

    def detect_handoff(self, message: str) -> Handoff | None:
        """Whether a message is an instruction. No model, no execution."""
        resolution = self._pipeline.resolve(message or "")
        return self._handoff_for(resolution, message or "")

    def set_executor(self, executor: ActionExecutor | None) -> None:
        self._execute = executor

    def set_user_name(self, name: str) -> None:
        self._user_name = name or ""

    # --- lifecycle -----------------------------------------------------------

    def preload(self) -> bool:
        self._manager.reset_failure()
        return self._manager.ensure_loaded()

    def release(self) -> None:
        self._manager.unload(reason="user request")

    def tick(self) -> None:
        self._manager.tick()

    def shutdown(self) -> None:
        self.clear()
        self._manager.shutdown()
