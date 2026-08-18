"""Local AI facade.

The router talks to this service; this service talks to `stc.intelligence`.
Its whole surface is two questions — *can you help?* and *what did they mean?* —
because that is the entirety of what STC delegates to a language model.

Note what is absent: no `chat()`, no `execute()`, no tool registry. There is
nowhere for the model to reach the rest of the application, by construction.
"""

from __future__ import annotations

from stc.commands.intent import Intent
from stc.commands.vocabulary import Action
from stc.core.config import IntelligenceConfig
from stc.core.errors import IntelligenceError, ResourceExhaustedError
from stc.core.logging_setup import get_logger
from stc.intelligence.context_budget import count_tokens, fit
from stc.intelligence.model_manager import ModelManager
from stc.intelligence.prompts import build_prompt_variants, build_user_prompt
from stc.intelligence.runtime import GenerationRequest
from stc.intelligence.schema import parse_model_output
from stc.models.command import CommandSource

_log = get_logger("services.intelligence")


class IntelligenceService:
    """Turns one sentence into one intent, and keeps nothing.

    **There is no conversation state here, and that is a memory decision as
    much as a design one.** Every call builds exactly two messages — a system
    prompt and the user's sentence — from scratch, so the context cost of the
    thousandth command is identical to the first. A rolling chat history would
    grow without limit inside a 1024-token window, and the first thing it
    would push out is the action catalogue.

    Rebuilding the system prompt per call is deliberate for a second reason:
    it embeds today's date, and a prompt cached across midnight resolves
    "tomorrow" to the wrong day.
    """

    def __init__(self, manager: ModelManager, config: IntelligenceConfig) -> None:
        self._manager = manager
        self._config = config

    # --- availability --------------------------------------------------------

    def is_available(self) -> bool:
        """Whether escalating to the model is worth attempting.

        Called on the hot path for every unmatched command, so it stays cheap:
        a settings check and a file-existence test, never a load.
        """
        return self._config.enabled and self._manager.is_available()

    def status(self) -> dict[str, object]:
        return self._manager.status()

    # --- interpretation ------------------------------------------------------

    def interpret(self, raw_text: str, normalized: str = "") -> Intent:
        """Ask the model what the user meant.

        Returns an `UNKNOWN` intent rather than raising when the model is
        unavailable or produces nothing usable: an unavailable assistant should
        degrade to "I didn't understand", not to an error.
        """
        prompt_text = normalized or raw_text
        if not prompt_text.strip():
            return self._unknown(raw_text, normalized)

        user_prompt = build_user_prompt(
            prompt_text,
            suppress_thinking=(
                self._manager.descriptor.supports_thinking and not self._config.thinking
            ),
        )
        # The budget is consulted *before* the prompt is built, which is the
        # only order that works: a prompt assembled first and measured
        # afterwards has already been paid for. `fit` then renders the richest
        # catalogue that leaves room for the sentence and the answer.
        budget = self._manager.budget()
        counter = self._manager.token_counter()
        system_prompt, _ = fit(
            build_prompt_variants(),
            budget,
            reserved=count_tokens(user_prompt, counter),
            counter=counter,
        )

        request = GenerationRequest(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=budget.output_tokens,
            temperature=self._config.temperature,
            json_only=True,
        )

        try:
            result = self._manager.generate(request)
        except ResourceExhaustedError as exc:
            _log.info("Skipped inference: %s", exc.user_message)
            return self._unknown(raw_text, normalized)
        except IntelligenceError as exc:
            _log.warning("Inference failed: %s", exc.detail or exc.user_message)
            return self._unknown(raw_text, normalized)

        payload = parse_model_output(result.text)
        _log.debug(
            "Model produced %s (confidence %.2f) in %d ms",
            payload["intent"], payload["confidence"], result.duration_ms,
        )

        return Intent.from_model_payload(
            payload, raw_input=raw_text, normalized=normalized
        )

    @staticmethod
    def _unknown(raw_text: str, normalized: str) -> Intent:
        return Intent(
            action=Action.UNKNOWN,
            source=CommandSource.MODEL,
            raw_input=raw_text,
            normalized=normalized,
        )

    # --- lifecycle -----------------------------------------------------------

    def preload(self) -> bool:
        """Load the model deliberately (a user pressing "Load now")."""
        self._manager.reset_failure()
        return self._manager.ensure_loaded()

    def release(self) -> None:
        self._manager.unload(reason="user request")

    def tick(self) -> None:
        """Idle/pressure housekeeping, driven by the application timer."""
        self._manager.tick()

    def shutdown(self) -> None:
        self._manager.shutdown()
