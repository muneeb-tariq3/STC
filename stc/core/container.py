"""Minimal service container.

STC wires its own dependencies explicitly — no third-party DI framework and no
import-time singletons. Services are registered as *factories* and built lazily
on first request, which is what keeps the cold-start footprint small: the AI
runtime, the voice engine and the Windows app index are never constructed
unless something actually asks for them.

Resolution is by type, so callers state what they need rather than how to build
it. Circular resolution is detected and reported rather than blowing the stack.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, TypeVar

from stc.core.errors import StartupError
from stc.core.logging_setup import get_logger

_log = get_logger("core.container")

T = TypeVar("T")


class ServiceContainer:
    """Lazy, type-keyed service registry."""

    def __init__(self) -> None:
        self._factories: dict[type, Callable[[ServiceContainer], Any]] = {}
        self._instances: dict[type, Any] = {}
        self._resolving: set[type] = set()
        self._lock = threading.RLock()

    # --- registration --------------------------------------------------------

    def register(
        self, key: type[T], factory: Callable[[ServiceContainer], T]
    ) -> None:
        """Register a lazily-constructed singleton."""
        with self._lock:
            self._factories[key] = factory

    def register_instance(self, key: type[T], instance: T) -> None:
        """Register an already-built object (config, event bus, …)."""
        with self._lock:
            self._instances[key] = instance

    # --- resolution ----------------------------------------------------------

    def resolve(self, key: type[T]) -> T:
        """Return the singleton for `key`, constructing it on first use."""
        with self._lock:
            if key in self._instances:
                return self._instances[key]

            factory = self._factories.get(key)
            if factory is None:
                raise StartupError(
                    "An internal component is missing.",
                    detail=f"no registration for {key.__name__}",
                )

            if key in self._resolving:
                chain = " -> ".join(sorted(k.__name__ for k in self._resolving))
                raise StartupError(
                    "An internal component is misconfigured.",
                    detail=f"circular dependency involving {key.__name__} ({chain})",
                )

            self._resolving.add(key)
            try:
                _log.debug("Constructing %s", key.__name__)
                instance = factory(self)
            finally:
                self._resolving.discard(key)

            self._instances[key] = instance
            return instance

    def is_constructed(self, key: type) -> bool:
        """True when the service exists — used to avoid waking idle subsystems."""
        with self._lock:
            return key in self._instances

    def constructed(self) -> list[Any]:
        with self._lock:
            return list(self._instances.values())

    def dispose(self) -> None:
        """Shut down constructed services in reverse construction order.

        Anything exposing ``shutdown()`` is given the chance to release
        handles — database connections, model weights, audio streams.
        """
        with self._lock:
            instances = list(self._instances.values())
            self._instances.clear()

        for instance in reversed(instances):
            shutdown = getattr(instance, "shutdown", None)
            if callable(shutdown):
                try:
                    shutdown()
                except Exception:
                    _log.exception("Error shutting down %s", type(instance).__name__)
