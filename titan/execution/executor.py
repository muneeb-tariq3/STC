"""The tool executor — Titan's security and control boundary.

The model chooses a tool and arguments. Nothing it chose runs until this class
has, in order:

1. confirmed the tool exists in the registry;
2. checked the tool's permission level against the policy;
3. validated and coerced the arguments against the tool's schema;
4. run the tool on a worker thread with a timeout;
5. caught every exception;
6. normalised whatever came back into a `ToolResult`.

It never raises. A caller always gets a `ToolResult`, and an unknown tool, bad
arguments, a timeout and a crash are all just results with ``ok=False`` and a
distinct ``error_code``.
"""

from __future__ import annotations

import logging
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FutureTimeout
from typing import Any

from titan.execution.permissions import PermissionPolicy
from titan.execution.results import ToolResult, normalize
from titan.tools.base import ToolArgumentError
from titan.tools.registry import ToolRegistry

_log = logging.getLogger("titan.executor")

DEFAULT_TIMEOUT_SECONDS = 20.0
MAX_TIMEOUT_SECONDS = 180.0
"""A deep web search is legitimately slow; nothing may exceed this."""


class ToolExecutor:
    def __init__(
        self,
        registry: ToolRegistry,
        permissions: PermissionPolicy | None = None,
        *,
        submit: Any = None,
    ) -> None:
        self._registry = registry
        self._permissions = permissions or PermissionPolicy()
        # `submit` lets the composition root route tool work onto STC's own
        # worker pool. Absent, a private single-thread pool is used, which is
        # what the unit tests exercise.
        self._submit = submit
        self._own_pool: ThreadPoolExecutor | None = None
        if submit is None:
            self._own_pool = ThreadPoolExecutor(
                max_workers=2, thread_name_prefix="titan-tool"
            )
            self._submit = self._own_pool.submit

    # --- API -----------------------------------------------------------

    def execute(self, tool_name: str, arguments: dict[str, Any] | None) -> ToolResult:
        arguments = arguments or {}
        name = (tool_name or "").strip()

        tool = self._registry.get(name)
        if tool is None:
            known = ", ".join(sorted(self._registry.names())) or "none"
            return ToolResult.failure(
                f"There is no tool called '{name}'. Available: {known}.",
                code="UNKNOWN_TOOL",
            )

        allowed, reason = self._permissions.check(tool.permission)
        if not allowed:
            return ToolResult.failure(reason, code="PERMISSION_DENIED")

        try:
            clean = tool.validate(arguments)
        except ToolArgumentError as exc:
            return ToolResult.failure(
                f"The arguments for '{name}' are not valid: {exc}",
                code="INVALID_ARGUMENTS",
                field=exc.field or "",
            )
        except Exception:  # a broken validate() is still the executor's problem
            _log.exception("validate() raised for tool %s", name)
            return ToolResult.failure(
                f"Could not check the arguments for '{name}'.", code="INVALID_ARGUMENTS"
            )

        timeout = min(
            MAX_TIMEOUT_SECONDS,
            max(1.0, getattr(tool.spec, "timeout_seconds", DEFAULT_TIMEOUT_SECONDS)),
        )

        try:
            future: Future = self._submit(tool.run, clean)
        except Exception:
            _log.exception("Could not submit tool %s", name)
            return ToolResult.failure(
                f"Could not start '{name}'.", code="SUBMIT_FAILED"
            )

        try:
            raw = future.result(timeout=timeout)
        except FutureTimeout:
            future.cancel()
            return ToolResult.failure(
                f"'{name}' took too long and was stopped.", code="TIMEOUT"
            )
        except Exception as exc:  # noqa: BLE001 -- the tool's failure, not ours
            _log.warning("Tool %s raised: %s", name, exc, exc_info=True)
            message = getattr(exc, "user_message", None) or f"'{name}' failed."
            return ToolResult.failure(str(message), code="TOOL_EXCEPTION")

        try:
            return normalize(raw)
        except Exception:
            _log.exception("Could not normalise the result of %s", name)
            return ToolResult.failure(
                f"'{name}' returned something unusable.", code="BAD_RESULT"
            )

    # --- lifecycle ---------------------------------------------------

    def shutdown(self) -> None:
        if self._own_pool is not None:
            self._own_pool.shutdown(wait=False, cancel_futures=True)
