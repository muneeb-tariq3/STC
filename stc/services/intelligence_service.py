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
from stc.intelligence.model_manager import ModelManager
from stc.intelligence.prompts import build_examples_block, build_system_prompt, build_user_prompt
from stc.intelligence.runtime import GenerationRequest
from stc.intelligence.schema import parse_model_output
from stc.models.command import CommandSource

_log = get_logger("services.intelligence")


class IntelligenceService:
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

        request = GenerationRequest(
            system_prompt=self._system_prompt(),
            user_prompt=build_user_prompt(
                prompt_text,
                suppress_thinking=(
                    self._manager.descriptor.supports_thinking and not self._config.thinking
                ),
            ),
            max_tokens=self._config.max_output_tokens,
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

    def _system_prompt(self) -> str:
        """System prompt plus few-shot examples, rebuilt per call.

        Rebuilding is deliberate: the prompt embeds today's date, and a prompt
        cached across midnight resolves "tomorrow" to the wrong day.
        """
        return f"{build_system_prompt()}\nExamples:\n{build_examples_block()}"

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
