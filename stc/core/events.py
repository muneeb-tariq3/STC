"""In-process event bus.

Services publish facts ("a task was created"); interested parties subscribe.
This is how a service tells the UI something changed without importing the
bridge layer — which would invert the dependency direction.

Delivery is synchronous and on the caller's thread. A subscriber that raises is
logged and skipped; one bad listener must never abort a service operation.
Handlers are held weakly where possible so a discarded controller does not keep
receiving events.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from stc.core.logging_setup import get_logger

_log = get_logger("core.events")


class Event(str, Enum):
    """The closed set of application events.

    Keeping this an enum (rather than free-form strings) means a typo is an
    ``AttributeError`` at import time instead of a silently dead subscription.
    """

    # lifecycle
    APP_READY = "app.ready"
    APP_SHUTTING_DOWN = "app.shutting_down"

    # data
    PROJECT_CHANGED = "data.project_changed"
    TASK_CHANGED = "data.task_changed"
    SCHEDULE_CHANGED = "data.schedule_changed"
    NOTE_CHANGED = "data.note_changed"
    RESOURCE_CHANGED = "data.resource_changed"
    OPERATION_CHANGED = "data.operation_changed"
    SETTING_CHANGED = "data.setting_changed"
    ACTIVITY_RECORDED = "data.activity_recorded"

    # command pipeline
    COMMAND_RECEIVED = "command.received"
    COMMAND_COMPLETED = "command.completed"
    COMMAND_REJECTED = "command.rejected"

    # intelligence
    MODEL_LOADING = "ai.model_loading"
    MODEL_READY = "ai.model_ready"
    MODEL_UNLOADED = "ai.model_unloaded"
    MODEL_FAILED = "ai.model_failed"

    # voice
    VOICE_LISTENING = "voice.listening"
    VOICE_PARTIAL = "voice.partial"
    VOICE_FINAL = "voice.final"
    VOICE_STOPPED = "voice.stopped"
    VOICE_PIPELINE = "voice.pipeline"
    """The audio/command sequence moved on — idle, listening, transcribing,
    processing, responding. Read by the assistant guide; nothing depends on it
    to function."""

    # runtime health
    RESOURCE_MODE_CHANGED = "runtime.resource_mode_changed"
    MEMORY_LEVEL_CHANGED = "runtime.memory_level_changed"
    """STC's own footprint crossed one of the product thresholds. Distinct
    from RESOURCE_MODE_CHANGED, which is about the machine."""
    NOTIFICATION_RAISED = "runtime.notification"


@dataclass(slots=True)
class EventMessage:
    """Envelope handed to every subscriber."""

    event: Event
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "unknown"


Subscriber = Callable[[EventMessage], None]


class EventBus:
    """Thread-safe synchronous publish/subscribe."""

    def __init__(self) -> None:
        self._subscribers: dict[Event, list[Subscriber]] = defaultdict(list)
        self._lock = threading.RLock()

    def subscribe(self, event: Event, handler: Subscriber) -> Callable[[], None]:
        """Register `handler`; returns a callable that unsubscribes it."""
        with self._lock:
            self._subscribers[event].append(handler)

        def unsubscribe() -> None:
            with self._lock:
                if handler in self._subscribers[event]:
                    self._subscribers[event].remove(handler)

        return unsubscribe

    def publish(self, event: Event, source: str = "unknown", **payload: Any) -> None:
        message = EventMessage(event=event, payload=payload, source=source)
        with self._lock:
            handlers = list(self._subscribers.get(event, ()))

        for handler in handlers:
            try:
                handler(message)
            except Exception:
                _log.exception("Event subscriber failed for %s", event.value)

    def clear(self) -> None:
        with self._lock:
            self._subscribers.clear()
