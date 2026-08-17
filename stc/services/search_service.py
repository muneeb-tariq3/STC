"""Universal search — the data behind the command palette.

Results are grouped by category in the order the design's palette shows them
(Commands, Projects, Tasks, Notes, Resources), and each group is capped so one
noisy category cannot push the others off screen.

Search runs on every keystroke, so it stays deliberately cheap: indexed LIKE
queries against small local tables, no model involvement, no fuzzy scoring pass
over the whole database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from stc.commands.resolver import NAVIGATION_TARGETS
from stc.core.logging_setup import get_logger
from stc.repositories.note_repository import NoteRepository
from stc.repositories.project_repository import ProjectRepository
from stc.repositories.resource_repository import ResourceRepository
from stc.repositories.task_repository import TaskRepository

_log = get_logger("services.search")

PER_GROUP_LIMIT = 5
MIN_QUERY_LENGTH = 2


@dataclass(slots=True)
class SearchResult:
    """One row in the palette."""

    category: str
    """Commands | Projects | Tasks | Notes | Resources"""

    title: str
    subtitle: str = ""
    icon: str = ""
    action: str = ""
    """The intent name to run when chosen."""

    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "title": self.title,
            "subtitle": self.subtitle,
            "icon": self.icon,
            "action": self.action,
            "payload": self.payload,
        }


# Static palette commands, always searchable regardless of stored data.
_COMMANDS: tuple[tuple[str, str, str, str, dict[str, Any]], ...] = (
    ("New Task", "Create a task", "add_circle", "CREATE_TASK", {}),
    ("New Project", "Create a project", "create_new_folder", "CREATE_PROJECT", {}),
    ("New Note", "Write a note", "edit_note", "CREATE_NOTE", {}),
    ("Assistant", "Ask STC or search the web", "auto_awesome", "NAVIGATE",
     {"target": "assistant"}),
    ("Applications", "Open or close a program", "apps", "NAVIGATE",
     {"target": "applications"}),
    ("Settings", "Open preferences", "settings", "NAVIGATE", {"target": "settings"}),
    ("Calendar", "Open the calendar", "calendar_month", "NAVIGATE", {"target": "calendar"}),
    ("Activity", "Recent activity", "history", "NAVIGATE", {"target": "activity"}),
)


class SearchService:
    def __init__(
        self,
        projects: ProjectRepository,
        tasks: TaskRepository,
        notes: NoteRepository,
        resources: ResourceRepository,
    ) -> None:
        self._projects = projects
        self._tasks = tasks
        self._notes = notes
        self._resources = resources

    def search(self, query: str, limit_per_group: int = PER_GROUP_LIMIT) -> list[SearchResult]:
        """Search everything. Returns [] for queries too short to be useful."""
        text = (query or "").strip()
        if len(text) < MIN_QUERY_LENGTH:
            return []

        results: list[SearchResult] = []
        results.extend(self._commands(text, limit_per_group))
        results.extend(self._pages(text, limit_per_group))

        for project in self._projects.search_by_name(text, limit=limit_per_group):
            results.append(SearchResult(
                category="Projects", title=project.name,
                subtitle=project.status.label, icon="folder_special",
                action="NAVIGATE", payload={"target": "projects", "projectId": project.id},
            ))

        for task in self._tasks.search(text, limit=limit_per_group):
            subtitle = task.project_name or task.status.label
            if task.due_on:
                subtitle = f"{subtitle} • due {task.due_on}"
            results.append(SearchResult(
                category="Tasks", title=task.title, subtitle=subtitle,
                icon="task_alt", action="NAVIGATE",
                payload={"target": "tasks", "taskId": task.id},
            ))

        for note in self._notes.search(text, limit=limit_per_group):
            results.append(SearchResult(
                category="Notes", title=note.title or "Untitled note",
                subtitle=note.body[:80], icon="description",
                action="NAVIGATE", payload={"target": "notes", "noteId": note.id},
            ))

        for resource in self._resources.search(text, limit=limit_per_group):
            results.append(SearchResult(
                category="Resources", title=resource.name,
                subtitle=resource.target, icon="link",
                action=_RESOURCE_ACTIONS.get(resource.kind.value, "OPEN_FILE"),
                payload={"resourceId": resource.id, "target": _open_target(resource)},
            ))

        return results

    def grouped(self, query: str) -> dict[str, list[dict[str, Any]]]:
        """Search results bucketed by category, ready for the palette model."""
        grouped: dict[str, list[dict[str, Any]]] = {}
        for result in self.search(query):
            grouped.setdefault(result.category, []).append(result.to_dict())
        return grouped

    # --- static sources ------------------------------------------------------

    @staticmethod
    def _commands(text: str, limit: int) -> list[SearchResult]:
        lowered = text.lower()
        matches = [
            SearchResult("Commands", title, subtitle, icon, action, dict(payload))
            for title, subtitle, icon, action, payload in _COMMANDS
            if lowered in title.lower() or lowered in subtitle.lower()
        ]
        return matches[:limit]

    @staticmethod
    def _pages(text: str, limit: int) -> list[SearchResult]:
        """Navigation targets matched by name ("go to calendar")."""
        lowered = text.lower()
        seen: set[str] = set()
        matches: list[SearchResult] = []
        for label, page in NAVIGATION_TARGETS.items():
            if lowered in label and page not in seen:
                seen.add(page)
                matches.append(SearchResult(
                    category="Commands", title=f"Go to {label.title()}",
                    subtitle="Navigate", icon="arrow_forward",
                    action="NAVIGATE", payload={"target": page},
                ))
        return matches[:limit]


_RESOURCE_ACTIONS = {
    "file": "OPEN_FILE",
    "folder": "OPEN_FOLDER",
    "url": "OPEN_URL",
    "application": "OPEN_APPLICATION",
    "note_link": "NAVIGATE",
}


def _open_target(resource: Any) -> str:
    """What to hand OPEN_* as its target.

    Files, folders and applications are opened *by name*: the handler resolves
    that name against this same resource table, which is exactly the allow-list
    check that makes opening safe. `OPEN_URL` has no such lookup — it opens what
    it is given — so a web resource must supply its actual address, or the
    browser would be sent to a page named "Design Docs".
    """
    return resource.target if resource.kind.value == "url" else resource.name
