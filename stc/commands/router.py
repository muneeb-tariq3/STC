"""The command router — orchestrates one pass through the pipeline.

    normalize -> deterministic resolve -> [escalate to SLM] -> validate
              -> dispatch -> respond -> record

The router owns the **deterministic-first policy**. The local model is consulted
only when the resolver abstains *and* the intelligence service is both enabled
and able to run within the current resource budget. If the model is unavailable
the router degrades to "I didn't understand that" rather than blocking or
failing — a slow assistant is worse than an honest one.

Everything here runs off the UI thread. The bridge marshals the result back.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from stc.commands.dispatcher import CommandDispatcher
from stc.commands.intent import Intent
from stc.commands.normalizer import normalize
from stc.commands.resolver import DeterministicResolver
from stc.commands.validator import IntentValidator
from stc.commands.vocabulary import Action
from stc.core.errors import MissingEntityError, StcError, UnsafeCommandError
from stc.core.events import Event, EventBus
from stc.core.logging_setup import get_logger
from stc.core.result import CommandResult
from stc.models.command import CommandSource, InputMode
from stc.repositories.command_repository import CommandHistoryRepository

_log = get_logger("commands.router")


class CommandRouter:
    """Single entry point for every user command."""

    def __init__(
        self,
        resolver: DeterministicResolver,
        validator: IntentValidator,
        dispatcher: CommandDispatcher,
        history: CommandHistoryRepository,
        events: EventBus,
        *,
        intelligence: IntelligenceService | None = None,  # noqa: F821 (late binding)
        responder: ResponseComposer | None = None,  # noqa: F821
        before_escalation: Callable[[], None] | None = None,
    ) -> None:
        self._resolver = resolver
        self._validator = validator
        self._dispatcher = dispatcher
        self._history = history
        self._events = events
        self._intelligence = intelligence
        self._responder = responder
        self._before_escalation = before_escalation

    # --- public API ----------------------------------------------------------

    def handle_text(
        self,
        text: str,
        *,
        input_mode: InputMode = InputMode.TEXT,
        confirmed: bool = False,
    ) -> CommandResult:
        """Interpret and execute a free-text or spoken command."""
        started = time.perf_counter()
        normalized = normalize(text)

        self._events.publish(
            Event.COMMAND_RECEIVED, source="router", text=text, mode=input_mode.value
        )

        intent = self._interpret(text, normalized)
        return self._finish(intent, confirmed, started, input_mode, text, normalized)

    def handle_intent(
        self, intent: Intent, *, confirmed: bool = False
    ) -> CommandResult:
        """Execute an intent the UI built directly (button, menu, palette).

        Still validated: a UI-issued intent gets the same entity coercion and
        target checks as a spoken one. There is no bypass.
        """
        started = time.perf_counter()
        return self._finish(
            intent, confirmed, started, intent.input_mode, intent.raw_input, intent.normalized
        )

    # --- pipeline stages -----------------------------------------------------

    def _interpret(self, text: str, normalized: str) -> Intent:
        """Resolve deterministically, escalating to the SLM only if needed."""
        deterministic = self._resolver.resolve(normalized, raw_input=text)
        if deterministic is not None:
            _log.debug("Resolved deterministically: %s", deterministic.action.value)
            return deterministic

        if self._intelligence is None or not self._intelligence.is_available():
            _log.debug("No deterministic match and SLM unavailable for %r", normalized)
            return Intent(
                action=Action.UNKNOWN,
                source=CommandSource.DETERMINISTIC,
                raw_input=text,
                normalized=normalized,
            )

        # The memory boundary. Everything the audio path is holding — the
        # microphone stream, the acoustic model, the PCM buffers — is released
        # here, *before* the language model is asked for anything, because
        # this is the first moment at which both would otherwise be resident.
        #
        # It is a callback rather than a call to the voice service because the
        # router must not know that audio exists; `stc.app` supplies it. A
        # failure to release is not a reason to lose the command.
        if self._before_escalation is not None:
            try:
                self._before_escalation()
            except Exception:
                _log.exception("Pre-inference release failed; continuing")

        try:
            return self._intelligence.interpret(text, normalized)
        except StcError as exc:
            _log.warning("SLM interpretation failed: %s", exc.detail or exc.user_message)
            return Intent(
                action=Action.UNKNOWN,
                source=CommandSource.MODEL,
                raw_input=text,
                normalized=normalized,
            )

    def _finish(
        self,
        intent: Intent,
        confirmed: bool,
        started: float,
        input_mode: InputMode,
        raw_input: str,
        normalized: str,
    ) -> CommandResult:
        intent.input_mode = input_mode

        try:
            validated = self._validator.validate(intent, confirmed=confirmed)
        except MissingEntityError as exc:
            result = CommandResult.needs_input(
                self._ask_for(exc.missing), exc.missing, intent=intent.action.value
            )
            result.data["source"] = intent.source.value
            self._record(intent, result, started, input_mode, raw_input, normalized)
            return result
        except UnsafeCommandError as exc:
            _log.info("Rejected %s: %s", intent.action.value, exc.detail or exc.user_message)
            result = CommandResult.rejected(
                exc.user_message, intent=intent.action.value, code=exc.code
            )
            result.data["source"] = intent.source.value
            self._events.publish(
                Event.COMMAND_REJECTED, source="router", intent=intent.action.value
            )
            self._record(intent, result, started, input_mode, raw_input, normalized)
            return result

        result = self._dispatcher.dispatch(validated)

        # Which route interpreted this. The Assistant page shows it, because
        # "handled locally, no model involved" is the claim the deterministic-
        # first design exists to make and the user should be able to see it.
        result.data["source"] = intent.source.value

        # Give the response composer a chance to phrase the outcome naturally.
        if self._responder is not None:
            result.message = self._responder.compose(validated, result)

        self._events.publish(
            Event.COMMAND_COMPLETED,
            source="router",
            intent=validated.action.value,
            status=result.status.value,
        )
        self._record(intent, result, started, input_mode, raw_input, normalized)
        return result

    @staticmethod
    def _ask_for(missing: list[str]) -> str:
        """Ask for exactly what's missing, in plain words."""
        prompts = {
            "title": "What should I call it?",
            "name": "What should I name it?",
            "task": "Which task?",
            "project": "Which project?",
            "date": "For when?",
            "time": "At what time?",
            "target": "What should I open?",
            "query": "What should I search for?",
            "body": "What should the note say?",
            "setting": "Which setting?",
            "value": "What should I set it to?",
        }
        if len(missing) == 1:
            return prompts.get(missing[0], f"I need the {missing[0]}.")
        listed = ", ".join(prompts.get(name, name) for name in missing)
        return f"I need a bit more: {listed}"

    def _record(
        self,
        intent: Intent,
        result: CommandResult,
        started: float,
        input_mode: InputMode,
        raw_input: str,
        normalized: str,
    ) -> None:
        """Append to command history.

        History is diagnostic, never load-bearing: a failure to write it must
        not turn a successful command into a failed one.
        """
        try:
            self._history.record(
                raw_input=raw_input,
                normalized=normalized,
                input_mode=input_mode,
                intent=intent.action.value,
                entities=intent.entities,
                source=intent.source,
                status=result.status.value,
                error_code=result.error_code or "",
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        except Exception:
            _log.exception("Could not record command history")

    # --- introspection -------------------------------------------------------

    def explain(self, text: str) -> dict[str, object]:
        """Dry-run the interpretation stages without executing.

        Used by the developer tools and by the pipeline tests to assert that a
        phrase resolves deterministically rather than reaching the model.
        """
        normalized = normalize(text)
        deterministic = self._resolver.resolve(normalized, raw_input=text)
        return {
            "input": text,
            "normalized": normalized,
            "deterministic": deterministic.action.value if deterministic else None,
            "entities": deterministic.entities if deterministic else {},
            "wouldEscalate": deterministic is None,
        }
