"""Dispatch — validated intent to handler to service.

The handler table is checked against the vocabulary at construction time, so a
new action without a handler fails at startup rather than when a user first
says it.

Handlers are thin adapters. They translate entities into service arguments and
service returns into a :class:`CommandResult`; they contain no business rules
of their own.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from stc.commands.intent import ValidatedIntent
from stc.commands.vocabulary import DISPATCHABLE, Action, spec_for
from stc.core.container import ServiceContainer
from stc.core.errors import StcError, UnsafeCommandError
from stc.core.logging_setup import get_logger
from stc.core.result import CommandResult

_log = get_logger("commands.dispatcher")

Handler = Callable[[ValidatedIntent], CommandResult]


class CommandDispatcher:
    """Routes a validated intent to the handler registered for its action."""

    def __init__(self, container: ServiceContainer) -> None:
        self._container = container
        self._handlers: dict[Action, Handler] = {}

    def register(self, action: Action, handler: Handler) -> None:
        if action not in DISPATCHABLE:
            raise UnsafeCommandError(detail=f"cannot register handler for {action!r}")
        self._handlers[action] = handler

    def register_all(self, handlers: dict[Action, Handler]) -> None:
        for action, handler in handlers.items():
            self.register(action, handler)

    def verify_coverage(self) -> None:
        """Fail loudly if any dispatchable action lacks a handler."""
        missing = sorted(a.value for a in DISPATCHABLE if a not in self._handlers)
        if missing:
            raise StcError(
                "Titan Controls is not fully configured.",
                detail=f"actions without handlers: {', '.join(missing)}",
            )
        _log.info("Command coverage verified: %d actions handled", len(self._handlers))

    def dispatch(self, intent: ValidatedIntent) -> CommandResult:
        """Execute `intent`, converting any STC error into a result envelope."""
        handler = self._handlers.get(intent.action)
        if handler is None:
            _log.error("No handler for %s", intent.action.value)
            return CommandResult.rejected(
                "I don't know how to do that yet.",
                intent=intent.action.value,
                code="NO_HANDLER",
            )

        # Destructive actions stop here until the UI comes back with an
        # explicit confirmation. `_confirmed` is set by the confirmation dialog
        # only; it is stripped from model output because it is not a declared
        # entity, so a model can never self-confirm a deletion.
        if intent.requires_confirmation and not intent.confirmed:
            spec = spec_for(intent.action)
            return CommandResult.rejected(
                f"This will {spec.description.lower().rstrip('.')} "
                "and can't be undone. Confirm to continue.",
                intent=intent.action.value,
                code="CONFIRMATION_REQUIRED",
            )

        started = time.perf_counter()
        try:
            result = handler(intent)
        except StcError as exc:
            _log.warning(
                "%s failed: %s (%s)", intent.action.value, exc.user_message, exc.detail
            )
            return CommandResult.failed(
                exc.user_message, intent=intent.action.value, code=exc.code
            )
        except Exception:
            _log.exception("Unhandled error in %s handler", intent.action.value)
            return CommandResult.failed(
                "Something went wrong on my side.",
                intent=intent.action.value,
                code="INTERNAL_ERROR",
            )

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        result.data.setdefault("durationMs", elapsed_ms)
        if result.intent is None:
            result.intent = intent.action.value
        return result
