"""Shared bridge behaviour."""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Qt, QTimer, Slot

from stc.core.logging_setup import get_logger

_log = get_logger("bridge")


class BridgeObject(QObject):
    """Base class for objects exposed to QML.

    Provides :meth:`post`, the one safe way to get back onto the UI thread from
    a worker or an event-bus callback.
    """

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

    def post(self, fn: Callable[[], None]) -> None:
        """Run `fn` on the UI thread as soon as the event loop is free.

        A zero-delay single-shot timer bound to *this* object is the simplest
        correct marshalling primitive in PySide6: the timer belongs to the
        object's thread affinity, so `fn` always runs where Qt expects.
        """
        QTimer.singleShot(0, self, fn)

    @staticmethod
    def from_qml(value: Any) -> Any:
        """Convert a value handed *in* from QML into plain Python.

        A JavaScript object literal — `Commands.runAction("X", { title: "…" })`
        — does not always arrive as a `dict`. Depending on the PySide6 version
        it can arrive as a `QJSValue` wrapper, and on PySide6 6.11 it does.
        Unwrapped, it fails every `**kwargs` expansion and `.get()` on the
        Python side, which silently breaks every button that carries data.

        Detected by duck typing rather than by importing `QJSValue`: this
        module is the base of the bridge layer and has no reason to depend on
        the QML engine, and `toVariant()` is the whole contract that matters.

        Recursive, because a nested object inside a payload has the same
        problem as the payload itself.
        """
        if hasattr(value, "toVariant"):
            value = value.toVariant()
        if isinstance(value, dict):
            return {key: BridgeObject.from_qml(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [BridgeObject.from_qml(item) for item in value]
        return value

    @staticmethod
    def to_variant(value: Any) -> Any:
        """Convert a domain object graph into something QML can read.

        QML understands dicts, lists and primitives. Anything with `to_dict()`
        is converted; everything else is passed through untouched.
        """
        if hasattr(value, "to_dict"):
            return value.to_dict()
        if isinstance(value, (list, tuple)):
            return [BridgeObject.to_variant(item) for item in value]
        if isinstance(value, dict):
            return {key: BridgeObject.to_variant(item) for key, item in value.items()}
        return value


def guarded(
    fn: Callable[..., Any] | None = None, *, default: Any = None
) -> Callable[..., Any]:
    """Decorator: never let an exception escape a Slot into the QML engine.

    An exception crossing back into Qt is either swallowed silently or takes
    the process down, depending on the build. Neither is a useful outcome, so
    slots log and return a benign value instead.

    `default` is what "benign" means for this slot. It matters for the read
    slots: a page binds `Data.tasks().length`, and handing QML `undefined`
    after a failed read turns a recoverable database hiccup into a broken
    binding. An empty list renders an empty page, which is honest and
    survivable.

    Usable bare (`@guarded`) or with the default (`@guarded(default=[])`).
    """

    def decorate(target: Callable[..., Any]) -> Callable[..., Any]:
        def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
            try:
                return target(self, *args, **kwargs)
            except Exception:
                _log.exception("Unhandled error in %s.%s", type(self).__name__, target.__name__)
                # A fresh copy per call: a shared mutable default would let one
                # caller's append leak into the next failure.
                return list(default) if isinstance(default, list) else (
                    dict(default) if isinstance(default, dict) else default
                )

        # `functools.wraps` rather than copying two attributes by hand: it also
        # sets `__wrapped__`, which is what lets `inspect.getsource` and a
        # debugger show the *slot* instead of this wrapper. Without it every
        # guarded slot introspects as an identical eight-line try/except.
        functools.wraps(target)(wrapper)
        return wrapper

    return decorate(fn) if fn is not None else decorate


__all__ = ["BridgeObject", "Qt", "Slot", "guarded"]
