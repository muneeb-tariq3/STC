"""The closed action vocabulary.

This module is the security boundary of the command pipeline. Anything the
application can be asked to do appears here exactly once, together with the
entities that action requires and the risk it carries. Nothing outside this
enum is dispatchable — not by voice, not by the local model, not by a plugin.

Adding an action is a deliberate act: add the enum member, add its
:class:`ActionSpec`, add a handler. Miss the handler and the dispatcher raises
at startup rather than at the user.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Action(str, Enum):
    """Every action STC can perform."""

    # --- tasks ---
    CREATE_TASK = "CREATE_TASK"
    UPDATE_TASK = "UPDATE_TASK"
    DELETE_TASK = "DELETE_TASK"
    COMPLETE_TASK = "COMPLETE_TASK"
    LIST_TASKS = "LIST_TASKS"
    SCHEDULE_TASK = "SCHEDULE_TASK"

    # --- projects ---
    CREATE_PROJECT = "CREATE_PROJECT"
    UPDATE_PROJECT = "UPDATE_PROJECT"
    DELETE_PROJECT = "DELETE_PROJECT"
    LIST_PROJECTS = "LIST_PROJECTS"

    # --- notes ---
    CREATE_NOTE = "CREATE_NOTE"
    UPDATE_NOTE = "UPDATE_NOTE"
    DELETE_NOTE = "DELETE_NOTE"

    # --- calendar ---
    CREATE_EVENT = "CREATE_EVENT"
    UPDATE_EVENT = "UPDATE_EVENT"
    DELETE_EVENT = "DELETE_EVENT"

    # --- resources ---
    CREATE_RESOURCE = "CREATE_RESOURCE"
    UPDATE_RESOURCE = "UPDATE_RESOURCE"
    DELETE_RESOURCE = "DELETE_RESOURCE"

    # --- operations log ---
    CREATE_OPERATION = "CREATE_OPERATION"
    UPDATE_OPERATION = "UPDATE_OPERATION"
    DELETE_OPERATION = "DELETE_OPERATION"
    LIST_OPERATIONS = "LIST_OPERATIONS"

    # --- Windows integration ---
    OPEN_APPLICATION = "OPEN_APPLICATION"
    CLOSE_APPLICATION = "CLOSE_APPLICATION"
    OPEN_FOLDER = "OPEN_FOLDER"
    OPEN_FILE = "OPEN_FILE"
    OPEN_URL = "OPEN_URL"
    WEB_SEARCH = "WEB_SEARCH"

    # --- application control ---
    NAVIGATE = "NAVIGATE"
    SEARCH = "SEARCH"
    CHANGE_SETTING = "CHANGE_SETTING"

    # --- conversational, no side effects ---
    ASSISTANT_ACTIVATED = "ASSISTANT_ACTIVATED"
    CONFIRM = "CONFIRM"
    CANCEL = "CANCEL"
    UNKNOWN = "UNKNOWN"
    """Reserved sentinel. Never dispatchable; always rejected."""


class RiskLevel(str, Enum):
    """How much damage a mistaken execution could do."""

    SAFE = "safe"
    """Read-only or in-app only. Execute without ceremony."""

    MODIFYING = "modifying"
    """Changes stored data. Reversible; logged to activity."""

    EXTERNAL = "external"
    """Leaves the application (launches a process, opens a URL).
    Targets must resolve through the resource/app allow-lists."""

    DESTRUCTIVE = "destructive"
    """Irreversible data loss. Requires explicit user confirmation, and that
    confirmation may never be supplied by the model."""


@dataclass(frozen=True, slots=True)
class ActionSpec:
    """The contract for one action."""

    action: Action
    risk: RiskLevel
    required: tuple[str, ...] = ()
    """Entities without which the action cannot run. Missing ones produce a
    NEEDS_INPUT result and a follow-up question — never a guess."""

    optional: tuple[str, ...] = ()
    description: str = ""
    confirm: bool = False
    """When true the UI must obtain a yes before the handler runs."""

    model_allowed: bool = True
    """False for actions the local SLM may never originate, regardless of how
    confident it is."""

    @property
    def known_entities(self) -> frozenset[str]:
        return frozenset(self.required) | frozenset(self.optional)


SPECS: dict[Action, ActionSpec] = {
    # --- tasks ---------------------------------------------------------------
    Action.CREATE_TASK: ActionSpec(
        Action.CREATE_TASK, RiskLevel.MODIFYING,
        required=("title",),
        optional=("date", "time", "priority", "project", "notes"),
        description="Create a task.",
    ),
    Action.UPDATE_TASK: ActionSpec(
        Action.UPDATE_TASK, RiskLevel.MODIFYING,
        required=("task",),
        optional=("title", "date", "time", "priority", "project", "status", "notes"),
        description="Change an existing task.",
    ),
    Action.DELETE_TASK: ActionSpec(
        Action.DELETE_TASK, RiskLevel.DESTRUCTIVE,
        required=("task",),
        description="Delete a task permanently.",
        confirm=True,
    ),
    Action.COMPLETE_TASK: ActionSpec(
        Action.COMPLETE_TASK, RiskLevel.MODIFYING,
        required=("task",),
        description="Mark a task done.",
    ),
    Action.LIST_TASKS: ActionSpec(
        Action.LIST_TASKS, RiskLevel.SAFE,
        optional=("project", "status", "date", "priority", "range"),
        description="List tasks.",
    ),
    Action.SCHEDULE_TASK: ActionSpec(
        Action.SCHEDULE_TASK, RiskLevel.MODIFYING,
        required=("task", "date"),
        optional=("time", "duration"),
        description="Put a task on the calendar.",
    ),

    # --- projects ------------------------------------------------------------
    Action.CREATE_PROJECT: ActionSpec(
        Action.CREATE_PROJECT, RiskLevel.MODIFYING,
        required=("name",),
        optional=("description", "date", "status"),
        description="Create a project.",
    ),
    Action.UPDATE_PROJECT: ActionSpec(
        Action.UPDATE_PROJECT, RiskLevel.MODIFYING,
        required=("project",),
        optional=("name", "description", "status", "date"),
        description="Change a project.",
    ),
    Action.DELETE_PROJECT: ActionSpec(
        Action.DELETE_PROJECT, RiskLevel.DESTRUCTIVE,
        required=("project",),
        description="Delete a project and its contents permanently.",
        confirm=True,
    ),
    Action.LIST_PROJECTS: ActionSpec(
        Action.LIST_PROJECTS, RiskLevel.SAFE,
        optional=("status",),
        description="List projects.",
    ),

    # --- notes ---------------------------------------------------------------
    Action.CREATE_NOTE: ActionSpec(
        Action.CREATE_NOTE, RiskLevel.MODIFYING,
        required=("body",),
        optional=("title", "project", "task"),
        description="Write a note.",
    ),

    Action.UPDATE_NOTE: ActionSpec(
        Action.UPDATE_NOTE, RiskLevel.MODIFYING,
        required=("note",),
        optional=("title", "body", "project", "task", "pinned"),
        description="Change a note.",
    ),
    Action.DELETE_NOTE: ActionSpec(
        Action.DELETE_NOTE, RiskLevel.DESTRUCTIVE,
        required=("note",),
        description="Delete a note permanently.",
        confirm=True,
    ),

    # --- calendar ------------------------------------------------------------
    Action.CREATE_EVENT: ActionSpec(
        Action.CREATE_EVENT, RiskLevel.MODIFYING,
        required=("title", "date"),
        optional=("time", "duration", "description", "project", "reminder"),
        description="Add a calendar entry.",
    ),
    Action.UPDATE_EVENT: ActionSpec(
        Action.UPDATE_EVENT, RiskLevel.MODIFYING,
        required=("event",),
        optional=("title", "date", "time", "duration", "description", "project", "reminder"),
        description="Change a calendar entry.",
    ),
    Action.DELETE_EVENT: ActionSpec(
        Action.DELETE_EVENT, RiskLevel.DESTRUCTIVE,
        required=("event",),
        description="Delete a calendar entry permanently.",
        confirm=True,
    ),

    # --- resources -----------------------------------------------------------
    # Resources are the allow-list OPEN_* resolves against, so creating one is
    # effectively granting STC permission to open a path. That decision stays
    # with the user: these are not model-allowed, and the service validates the
    # target the same way the command validator checks an OPEN_* target.
    Action.CREATE_RESOURCE: ActionSpec(
        Action.CREATE_RESOURCE, RiskLevel.MODIFYING,
        required=("name", "kind", "target"),
        optional=("description", "project"),
        description="Register a folder, file, site or app.",
        model_allowed=False,
    ),
    Action.UPDATE_RESOURCE: ActionSpec(
        Action.UPDATE_RESOURCE, RiskLevel.MODIFYING,
        required=("resource",),
        optional=("name", "kind", "target", "description", "project", "pinned"),
        description="Change a registered resource.",
        model_allowed=False,
    ),
    Action.DELETE_RESOURCE: ActionSpec(
        Action.DELETE_RESOURCE, RiskLevel.DESTRUCTIVE,
        required=("resource",),
        description="Remove a registered resource permanently.",
        confirm=True,
        model_allowed=False,
    ),

    # --- operations log ------------------------------------------------------
    Action.CREATE_OPERATION: ActionSpec(
        Action.CREATE_OPERATION, RiskLevel.MODIFYING,
        required=("title",),
        optional=("category", "date", "amount", "currency", "status", "project", "notes"),
        description="Log an operations entry.",
    ),
    Action.UPDATE_OPERATION: ActionSpec(
        Action.UPDATE_OPERATION, RiskLevel.MODIFYING,
        required=("operation",),
        optional=("title", "category", "date", "amount", "currency", "status",
                  "project", "notes"),
        description="Change an operations entry.",
    ),
    Action.DELETE_OPERATION: ActionSpec(
        Action.DELETE_OPERATION, RiskLevel.DESTRUCTIVE,
        required=("operation",),
        description="Delete an operations entry permanently.",
        confirm=True,
    ),
    Action.LIST_OPERATIONS: ActionSpec(
        Action.LIST_OPERATIONS, RiskLevel.SAFE,
        optional=("status", "category", "project", "range"),
        description="List operations entries.",
    ),

    # --- Windows -------------------------------------------------------------
    Action.OPEN_APPLICATION: ActionSpec(
        Action.OPEN_APPLICATION, RiskLevel.EXTERNAL,
        required=("target",),
        description="Launch a Windows application.",
    ),
    Action.CLOSE_APPLICATION: ActionSpec(
        Action.CLOSE_APPLICATION, RiskLevel.EXTERNAL,
        required=("target",),
        optional=("pid",),
        description="Close a running application.",
        # `pid` is declared here so the Applications page can close the exact
        # window it listed rather than a name that may match three of them. It
        # is in `UI_ONLY_ENTITIES`, so the validator drops it from anything the
        # user interface did not originate — see validator.py step 3.
    ),
    Action.OPEN_FOLDER: ActionSpec(
        Action.OPEN_FOLDER, RiskLevel.EXTERNAL,
        required=("target",),
        description="Open a folder in Explorer.",
    ),
    Action.OPEN_FILE: ActionSpec(
        Action.OPEN_FILE, RiskLevel.EXTERNAL,
        required=("target",),
        description="Open a file with its default program.",
    ),
    Action.OPEN_URL: ActionSpec(
        Action.OPEN_URL, RiskLevel.EXTERNAL,
        required=("target",),
        description="Open a web address in the default browser.",
    ),
    Action.WEB_SEARCH: ActionSpec(
        Action.WEB_SEARCH, RiskLevel.EXTERNAL,
        required=("query",),
        optional=("engine",),
        description="Search the web in the default browser.",
    ),

    # --- application ---------------------------------------------------------
    Action.NAVIGATE: ActionSpec(
        Action.NAVIGATE, RiskLevel.SAFE,
        required=("target",),
        description="Go to a page inside Titan Controls.",
    ),
    Action.SEARCH: ActionSpec(
        Action.SEARCH, RiskLevel.SAFE,
        required=("query",),
        optional=("scope",),
        description="Search inside Titan Controls.",
    ),
    Action.CHANGE_SETTING: ActionSpec(
        Action.CHANGE_SETTING, RiskLevel.MODIFYING,
        required=("setting", "value"),
        description="Change an application setting.",
        model_allowed=False,
        # The model may not reconfigure the application. Settings changes come
        # from the Settings UI or an exact deterministic phrase only.
    ),

    # --- conversational ------------------------------------------------------
    Action.ASSISTANT_ACTIVATED: ActionSpec(
        Action.ASSISTANT_ACTIVATED, RiskLevel.SAFE,
        description="Acknowledge activation.",
    ),
    Action.CONFIRM: ActionSpec(
        Action.CONFIRM, RiskLevel.SAFE,
        description="Approve the pending command.",
        model_allowed=False,
        # Deliberately not model-allowed. CONFIRM is what authorises a
        # destructive action, so it may only come from an exact spoken phrase
        # matched deterministically, or from the confirmation dialog. If the
        # model could emit it, an ambiguous sentence could approve a deletion.
    ),
    Action.CANCEL: ActionSpec(
        Action.CANCEL, RiskLevel.SAFE,
        description="Abandon the pending command.",
    ),
}

DISPATCHABLE: frozenset[Action] = frozenset(SPECS)
"""Actions with a spec. `Action.UNKNOWN` is deliberately absent."""

MODEL_ALLOWED: frozenset[Action] = frozenset(
    action for action, spec in SPECS.items() if spec.model_allowed
)
"""The subset the local SLM is permitted to emit. Enforced by the validator."""


def spec_for(action: Action) -> ActionSpec:
    """Look up an action's contract.

    Raises :class:`KeyError` for `UNKNOWN` and anything unspecced — callers in
    the validator convert that into a rejection.
    """
    return SPECS[action]


def parse_action(raw: str) -> Action:
    """Convert model or user text to an Action, or `UNKNOWN`.

    Never raises: unrecognised text becomes `UNKNOWN`, which the validator
    rejects. This is the only place raw strings become actions.
    """
    try:
        return Action(str(raw).strip().upper())
    except ValueError:
        return Action.UNKNOWN


# Sanity check at import time: every dispatchable action must have a spec whose
# `action` field agrees with its key. A copy-paste error fails the build, not a
# user's command.
for _key, _spec in SPECS.items():
    assert _key is _spec.action, f"vocabulary mismatch: {_key} vs {_spec.action}"
assert Action.UNKNOWN not in SPECS, "UNKNOWN must never be dispatchable"

_ALL_ENTITIES: frozenset[str] = frozenset(
    entity for spec in SPECS.values() for entity in spec.known_entities
)

KNOWN_ENTITIES = _ALL_ENTITIES
"""Union of every entity name any action understands. The validator strips
anything outside this set so a hallucinated key cannot reach a handler."""
