"""Whether a tool's permission class is allowed to run at all.

A thin, explicit policy: each `PermissionLevel` maps to a predicate. The
predicates are supplied by the composition root (`stc.app`), which reads them
from the existing Windows/permission settings — so turning "opening files" off
in Settings turns off Titan's filesystem tools too, with no new setting.

`READ` is always allowed. Everything else is gated.
"""

from __future__ import annotations

from collections.abc import Callable

from titan.tools.base import PermissionLevel

Predicate = Callable[[], bool]


def _always() -> bool:
    return True


class PermissionPolicy:
    def __init__(
        self,
        *,
        allow_act: Predicate | bool = True,
        allow_external: Predicate | bool = True,
        allow_system: Predicate | bool = True,
    ) -> None:
        self._checks: dict[PermissionLevel, Predicate] = {
            PermissionLevel.READ: _always,
            PermissionLevel.ACT: self._as_predicate(allow_act),
            PermissionLevel.EXTERNAL: self._as_predicate(allow_external),
            PermissionLevel.SYSTEM: self._as_predicate(allow_system),
        }

    @staticmethod
    def _as_predicate(value: Predicate | bool) -> Predicate:
        if callable(value):
            return value
        return (lambda: True) if value else (lambda: False)

    def check(self, level: PermissionLevel) -> tuple[bool, str]:
        """Returns ``(allowed, reason)``. ``reason`` is user-facing when denied."""
        predicate = self._checks.get(level)
        if predicate is None:
            return False, f"unknown permission level '{level}'"
        try:
            allowed = bool(predicate())
        except Exception:  # a broken settings read must not crash the turn
            allowed = False
        if allowed:
            return True, ""
        return False, self._denial_reason(level)

    @staticmethod
    def _denial_reason(level: PermissionLevel) -> str:
        return {
            PermissionLevel.ACT: "Making changes is switched off for Titan.",
            PermissionLevel.EXTERNAL: "Web and browser actions are switched off.",
            PermissionLevel.SYSTEM: "Filesystem access is switched off.",
        }.get(level, "That action is not permitted.")
