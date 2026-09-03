"""Titan's tools: the closed set of things the model may ask to have done.

`titan.tools.base` and `titan.tools.registry` are pure. The concrete tool
modules wrap existing STC services — they add no capability a service did not
already expose, and every one of them goes through
`titan.execution.executor.ToolExecutor`, which is the security boundary.

Adding a capability to Titan means writing a `TitanTool` and registering it.
It never means adding a workflow to the page.
"""

from __future__ import annotations

from titan.tools.base import (
    PermissionLevel,
    TitanTool,
    ToolArgumentError,
    ToolParameter,
    ToolSpec,
)
from titan.tools.registry import ToolRegistry

__all__ = [
    "PermissionLevel",
    "TitanTool",
    "ToolArgumentError",
    "ToolParameter",
    "ToolRegistry",
    "ToolSpec",
]
