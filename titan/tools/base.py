"""The generic tool interface.

Every capability Titan has is a `TitanTool`. A tool declares:

* ``name`` — the identifier the model uses in ``{"action":"tool","tool":...}``;
* ``description`` — one line, shown to the model in the catalogue;
* an **input schema** — `ToolParameter` list, used both to prompt the model and
  to validate what it sends back;
* a **permission level** — checked by `titan.execution.permissions` before the
  tool runs;
* ``run(arguments)`` — the work, returning a `ToolResult`.

`run` is synchronous. STC's whole core is synchronous-on-a-worker-thread and
the executor already runs tools inside the heavy pool with a timeout; adding an
event loop for `async def` would buy nothing and fight the rest of the
codebase. (The original brief said `async def execute`; this is the adaptation
to the host architecture.)
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from titan.execution.results import ToolResult


class ToolArgumentError(Exception):
    """The arguments the model sent do not fit the tool's schema.

    Raised by `TitanTool.validate`; the executor turns it into a structured
    ``invalid_arguments`` result rather than letting it reach the model as a
    traceback.
    """

    def __init__(self, message: str, *, field: str | None = None) -> None:
        self.field = field
        super().__init__(message)


class PermissionLevel(str, Enum):
    """How far a tool reaches, cheapest and safest first.

    The executor's `PermissionPolicy` maps each level onto a yes/no. A level is
    a property of the *tool*, declared once, so a new tool cannot quietly get
    more reach than its class allows.
    """

    READ = "read"
    """Reads STC's own data or does pure computation. No side effects."""

    ACT = "act"
    """Changes STC's stored data or navigates the app. Reversible, logged."""

    EXTERNAL = "external"
    """Leaves the machine: a web search, opening a URL in the browser."""

    SYSTEM = "system"
    """Touches the filesystem or the OS. The most restricted class."""


@dataclass(slots=True)
class ToolParameter:
    name: str
    type: str = "string"
    """One of: string, integer, number, boolean, object."""
    required: bool = False
    description: str = ""
    default: Any = None
    choices: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "name": self.name,
            "type": self.type,
            "required": self.required,
            "description": self.description,
        }
        if self.choices:
            out["choices"] = list(self.choices)
        if self.default is not None:
            out["default"] = self.default
        return out


@dataclass(slots=True)
class ToolSpec:
    name: str
    description: str
    permission: PermissionLevel = PermissionLevel.READ
    parameters: list[ToolParameter] = field(default_factory=list)
    timeout_seconds: float = 20.0
    """The executor cancels a tool that runs longer than this."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "permission": self.permission.value,
            "parameters": [param.to_dict() for param in self.parameters],
            "timeoutSeconds": self.timeout_seconds,
        }

    def compact(self) -> str:
        """One line for the model's catalogue: ``name(req!, opt?) — description``."""
        parts = []
        for param in self.parameters:
            mark = "!" if param.required else "?"
            parts.append(f"{param.name}{mark}")
        args = f"({', '.join(parts)})" if parts else "()"
        return f"{self.name}{args} — {self.description}"


class TitanTool(abc.ABC):
    """Base class for a Titan capability."""

    #: Subclasses set this, usually in ``__init__``.
    spec: ToolSpec

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def permission(self) -> PermissionLevel:
        return self.spec.permission

    # --- validation --------------------------------------------------------

    def validate(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Coerce and check ``arguments`` against the declared parameters.

        * unknown keys are dropped (a hallucinated argument cannot reach `run`);
        * a missing required parameter raises `ToolArgumentError`;
        * types are coerced where it is safe (``"3"`` -> ``3`` for an integer);
        * ``choices`` are enforced.
        """
        if not isinstance(arguments, dict):
            raise ToolArgumentError("arguments must be an object")

        declared = {param.name: param for param in self.spec.parameters}
        clean: dict[str, Any] = {}

        for key, value in arguments.items():
            param = declared.get(key)
            if param is None:
                continue  # drop unknown keys silently
            clean[key] = self._coerce(param, value)

        for param in self.spec.parameters:
            if param.name in clean:
                continue
            if param.required:
                raise ToolArgumentError(
                    f"missing required argument '{param.name}'", field=param.name
                )
            if param.default is not None:
                clean[param.name] = param.default

        return clean

    @staticmethod
    def _coerce(param: ToolParameter, value: Any) -> Any:
        if value is None:
            raise ToolArgumentError(f"'{param.name}' cannot be null", field=param.name)
        try:
            if param.type == "integer":
                value = int(value)
            elif param.type == "number":
                value = float(value)
            elif param.type == "boolean":
                if isinstance(value, str):
                    value = value.strip().lower() in {"true", "yes", "1", "on"}
                else:
                    value = bool(value)
            elif param.type == "object":
                if not isinstance(value, dict):
                    raise ToolArgumentError(
                        f"'{param.name}' must be an object", field=param.name
                    )
            else:  # string
                value = str(value).strip()
        except (TypeError, ValueError) as exc:
            raise ToolArgumentError(
                f"'{param.name}' is not a valid {param.type}", field=param.name
            ) from exc

        if param.choices and str(value) not in param.choices:
            raise ToolArgumentError(
                f"'{param.name}' must be one of {', '.join(param.choices)}",
                field=param.name,
            )
        return value

    # --- work ------------------------------------------------------------

    @abc.abstractmethod
    def run(self, arguments: dict[str, Any]) -> ToolResult:
        """Do the work. Arguments have already been validated.

        Return a `ToolResult`. Raising is tolerated — the executor converts an
        exception into a failed result — but returning a structured error is
        better, because it can carry a summary the model can act on.
        """
        raise NotImplementedError
