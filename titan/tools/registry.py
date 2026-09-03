"""The tool registry.

`register(tool)`, `get(name)`, `schemas()` — the whole surface. It is the
closed vocabulary of Titan's *actions*, the counterpart of
`stc.commands.vocabulary` for the command pipeline: the model is only ever
shown these names, and the executor refuses anything not in here.
"""

from __future__ import annotations

from titan.tools.base import TitanTool


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, TitanTool] = {}

    def register(self, tool: TitanTool) -> TitanTool:
        name = tool.name
        if not name or not name.replace("_", "").isalnum():
            raise ValueError(f"invalid tool name: {name!r}")
        if name in self._tools:
            raise ValueError(f"tool already registered: {name}")
        self._tools[name] = tool
        return tool

    def register_all(self, tools: list[TitanTool]) -> None:
        for tool in tools:
            self.register(tool)

    def get(self, name: str) -> TitanTool | None:
        return self._tools.get((name or "").strip())

    def has(self, name: str) -> bool:
        return (name or "").strip() in self._tools

    def all(self) -> list[TitanTool]:
        return list(self._tools.values())

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self) -> list[dict]:
        """Full machine-readable schema for every tool — for a UI panel and
        for anyone wanting to see exactly what Titan can do."""
        return [tool.spec.to_dict() for tool in self._tools.values()]

    def catalogue(self, *, only: list[str] | None = None) -> str:
        """The compact one-line-per-tool listing the model is prompted with.

        ``only`` trims it to a shortlist when the window is tight — the planner
        passes the tools it judged plausible.
        """
        tools = self._tools.values()
        if only:
            wanted = {name.strip() for name in only}
            picked = [tool for tool in tools if tool.name in wanted]
            tools = picked or list(self._tools.values())
        return "\n".join(sorted(tool.spec.compact() for tool in tools))

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and name in self._tools
