"""The execution half of Titan: whether and how a chosen tool may run.

The model decides *what* to use. This package decides *whether* it may and
*how* it runs: argument validation, tool existence, permission checks, timeout
enforcement, exception handling, and result normalisation. Pure — no `stc`
import — so it is testable with fake tools.
"""

from __future__ import annotations

from titan.execution.executor import ToolExecutor
from titan.execution.permissions import PermissionPolicy
from titan.execution.results import ToolResult

__all__ = ["PermissionPolicy", "ToolExecutor", "ToolResult"]
