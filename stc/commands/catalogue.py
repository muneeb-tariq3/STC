"""What the assistant can actually be asked to do.

This is the source for the **Assistant Usage & Commands** page, and it exists
as data in the command layer rather than as a list in QML for one reason: a
page that advertises commands the application does not have is worse than no
page at all. Everything here is checked against the real pipeline —
`tests/test_assistant_guide.py` resolves every rule-routed example through the
actual `DeterministicResolver` and asserts it produces the action claimed
beside it, so an example cannot rot without the suite failing.

Three things are deliberately *not* here:

* **no new capability.** Every entry is a phrasing of an action that already
  exists in `vocabulary.SPECS`; nothing gains a command by being listed;
* **no execution path.** The page runs these through `Commands.submit`, the
  same entry point the command bar and the microphone use, so "Tap to test"
  is the ordinary pipeline and a destructive example still has to be confirmed
  in the ordinary dialog;
* **no free text.** `action` is an `Action` member, so an entry naming a
  command STC cannot perform fails at import.
"""

from __future__ import annotations

from dataclasses import dataclass

from stc.commands.validator import UI_ONLY_ENTITIES
from stc.commands.vocabulary import (
    MODEL_ALLOWED,
    SPECS,
    Action,
    RiskLevel,
    spec_for,
)


class Category:
    """The groupings the page filters by."""

    CRUD = "CRUD Operations"
    QUERIES = "Queries"
    NAVIGATION = "Navigation"
    SYSTEM = "System Controls"
    ASSISTANT = "Assistant Controls"

    ORDER: tuple[str, ...] = (CRUD, QUERIES, NAVIGATION, SYSTEM, ASSISTANT)

    SHORT: dict[str, str] = {
        CRUD: "CRUD",
        QUERIES: "Queries",
        NAVIGATION: "Navigate",
        SYSTEM: "System",
        ASSISTANT: "Assistant",
    }
    """Labels for the segmented filter. The full names do not fit six segments
    at the 1024px minimum window width, and a control that overflows its page
    is worse than one that abbreviates."""


@dataclass(frozen=True, slots=True)
class CommandExample:
    """One phrasing the user can copy, tap, or say."""

    text: str
    action: Action
    category: str
    hint: str
    """What it does, in the user's terms rather than the action's."""

    by_rule: bool = True
    """True when the deterministic resolver answers this without a model.

    Shown on the page, because "handled locally, nothing loaded" is the claim
    the deterministic-first design exists to make and the user should be able
    to see which examples make it.
    """

    def to_dict(self) -> dict[str, object]:
        spec = spec_for(self.action)
        return {
            "text": self.text,
            "action": self.action.value,
            "category": self.category,
            "hint": self.hint,
            "byRule": self.by_rule,
            "risk": spec.risk.value,
            # The page marks these so nobody taps "test" on a delete expecting
            # a dry run. The confirmation itself is the pipeline's, not the
            # page's — this flag only decides whether a badge is drawn.
            "confirms": spec.confirm,
            # The arguments, from the spec rather than from prose. The page
            # showing "needs a title" and the validator requiring one are then
            # the same fact, and cannot drift apart.
            "required": list(spec.required),
            "optional": list(spec.optional),
        }


EXAMPLES: tuple[CommandExample, ...] = (
    # --- CRUD ----------------------------------------------------------------
    CommandExample(
        "add task review the budget tomorrow", Action.CREATE_TASK, Category.CRUD,
        "Creates a task and reads the due date out of the sentence.",
    ),
    CommandExample(
        "create a task", Action.CREATE_TASK, Category.CRUD,
        "Asks what to call it rather than inventing a title.",
    ),
    CommandExample(
        "finish task send the invoice", Action.COMPLETE_TASK, Category.CRUD,
        "Marks a task done by name.",
    ),
    CommandExample(
        "delete the task call the bank", Action.DELETE_TASK, Category.CRUD,
        "Asks for confirmation first. Nothing is deleted without a yes.",
    ),
    CommandExample(
        "create project Website Refresh", Action.CREATE_PROJECT, Category.CRUD,
        "Creates a project, keeping your capitalisation.",
    ),
    CommandExample(
        "schedule a meeting with the supplier on friday at 3",
        Action.CREATE_EVENT, Category.CRUD,
        "Adds a calendar entry with the day and time resolved.",
    ),
    CommandExample(
        "note that the rack has two spare units", Action.CREATE_NOTE, Category.CRUD,
        "Writes a note; the first line becomes its title.",
    ),
    CommandExample(
        "I need to remember to renew the office insurance next week",
        Action.CREATE_TASK, Category.CRUD,
        "No rule matches this phrasing, so the local model reads it.",
        by_rule=False,
    ),
    CommandExample(
        "put a client call in the calendar for friday afternoon",
        Action.CREATE_EVENT, Category.CRUD,
        "Also model-read: a calendar entry described rather than dictated.",
        by_rule=False,
    ),

    # --- queries -------------------------------------------------------------
    CommandExample(
        "list my tasks", Action.LIST_TASKS, Category.QUERIES,
        "Lists everything outstanding.",
    ),
    CommandExample(
        "list my tasks for today", Action.LIST_TASKS, Category.QUERIES,
        "Narrows the list to a day. 'tomorrow' works too.",
    ),
    CommandExample(
        "what are my tasks", Action.LIST_TASKS, Category.QUERIES,
        "The same question asked the other way round.",
    ),
    CommandExample(
        "list my projects", Action.LIST_PROJECTS, Category.QUERIES,
        "Lists every project.",
    ),

    # --- navigation ----------------------------------------------------------
    CommandExample(
        "go to projects", Action.NAVIGATE, Category.NAVIGATION,
        "Moves to a page. Unknown page names are refused, not guessed at.",
    ),
    CommandExample(
        "go to calendar", Action.NAVIGATE, Category.NAVIGATION,
        "Opens the calendar.",
    ),
    CommandExample(
        "show my tasks", Action.NAVIGATE, Category.NAVIGATION,
        "Opens the Tasks page — 'list my tasks' answers in place instead.",
    ),
    CommandExample(
        "open settings", Action.NAVIGATE, Category.NAVIGATION,
        "In-app pages win over Windows applications of the same name.",
    ),

    # --- system --------------------------------------------------------------
    CommandExample(
        "open chrome", Action.OPEN_APPLICATION, Category.SYSTEM,
        "Launches an installed application by name.",
    ),
    CommandExample(
        "close chrome", Action.CLOSE_APPLICATION, Category.SYSTEM,
        "Closes a running application. Windows' own processes are never closed.",
    ),
    CommandExample(
        "open the downloads folder", Action.OPEN_FOLDER, Category.SYSTEM,
        "Opens a folder you have registered under Resources.",
    ),
    CommandExample(
        "open github.com", Action.OPEN_URL, Category.SYSTEM,
        "Hands a web address to your default browser.",
    ),
    CommandExample(
        "search for local ai models", Action.WEB_SEARCH, Category.SYSTEM,
        "Builds a search URL and opens it. Nothing is sent anywhere else.",
    ),

    # --- assistant -----------------------------------------------------------
    CommandExample(
        "titan", Action.ASSISTANT_ACTIVATED, Category.ASSISTANT,
        "The wake word. Spoken on its own, it just says hello.",
    ),
    CommandExample(
        "yes", Action.CONFIRM, Category.ASSISTANT,
        "Approves a pending deletion. Matched as a whole utterance only, and "
        "never available to the model.",
    ),
    CommandExample(
        "cancel", Action.CANCEL, Category.ASSISTANT,
        "Abandons whatever is pending.",
    ),
)


def catalogue() -> list[dict[str, object]]:
    """The examples, shaped for QML."""
    return [example.to_dict() for example in EXAMPLES]


def categories() -> list[dict[str, object]]:
    """Category names with their counts, for the page's filter control."""
    counts: dict[str, int] = {name: 0 for name in Category.ORDER}
    for example in EXAMPLES:
        counts[example.category] += 1
    return [
        {"value": "all", "label": "All", "count": len(EXAMPLES)},
        *(
            {"value": name, "label": Category.SHORT[name], "count": counts[name]}
            for name in Category.ORDER
            if counts[name]
        ),
    ]


# Import-time sanity, in the same spirit as `vocabulary`'s: an example naming a
# category the filter cannot show, or a destructive action whose spec has
# quietly stopped requiring confirmation, is a build failure rather than
# something a user discovers.
for _example in EXAMPLES:
    assert _example.category in Category.ORDER, f"unknown category: {_example.category}"
    _spec = spec_for(_example.action)
    assert _spec.risk is not RiskLevel.DESTRUCTIVE or _spec.confirm, (
        f"{_example.action.value} is destructive but no longer confirms"
    )


# ---------------------------------------------------------------------------
# The capability list
# ---------------------------------------------------------------------------

def capabilities() -> list[dict[str, object]]:
    """Every dispatchable action, with its real arguments and its real limits.

    Generated from `vocabulary.SPECS`, which is the same table the dispatcher
    checks its coverage against and the validator prunes entities with. There
    is deliberately no second list: a Support page maintained by hand is a
    Support page that is wrong within a release, and the failure mode is a user
    typing a command that was removed six months ago.

    `UNKNOWN` and the two conversational answers are excluded — they are
    protocol, not capability, and nobody needs to be told they can say "yes".
    """
    excluded = {Action.UNKNOWN, Action.CONFIRM, Action.CANCEL,
                Action.ASSISTANT_ACTIVATED}
    rows = []
    for action in sorted(SPECS, key=lambda item: item.value):
        if action in excluded:
            continue
        spec = SPECS[action]
        rows.append({
            "action": action.value,
            "label": action.value.replace("_", " ").title(),
            "description": spec.description,
            "required": list(spec.required),
            # Entities only a real UI click may supply are listed separately:
            # they are part of the contract, and they are the reason a spoken
            # command cannot name a process by number.
            "optional": [
                name for name in spec.optional if name not in UI_ONLY_ENTITIES
            ],
            "uiOnly": [name for name in spec.optional if name in UI_ONLY_ENTITIES],
            "risk": spec.risk.value,
            "confirms": spec.confirm,
            # Whether an interpreted sentence may originate it at all. False
            # here means: a button can, a model never.
            "byRequest": action in MODEL_ALLOWED,
        })
    return rows


def surfaces() -> list[dict[str, object]]:
    """What each entry point can do, described from the same registry.

    Two surfaces, one vocabulary. The Assistant and Titan reach exactly
    the same actions through exactly the same validator; what differs is how a
    request gets there, and that is what this describes. Counts are computed
    rather than written down, so the page cannot claim a number the vocabulary
    does not support.
    """
    total = len(capabilities())
    by_request = sum(1 for row in capabilities() if row["byRequest"])
    confirming = sum(1 for row in capabilities() if row["confirms"])
    return [
        {
            "name": "Assistant",
            "icon": "auto_awesome",
            "summary": (
                "Type or say a command and it runs. Best when you already "
                "know what you want."
            ),
            "points": [
                f"{total} actions, all through the same validator",
                "Rules answer the common phrasings with nothing loaded",
                "Falls back to on-device interpretation only when they cannot",
            ],
        },
        {
            "name": "Titan",
            "icon": "forum",
            "summary": (
                "Talk to it. It answers from your data, suggests approaches, "
                "and carries out what you ask."
            ),
            "points": [
                f"The same {by_request} requestable actions, same checks",
                "Answers questions about your tasks without loading anything",
                f"{confirming} actions always ask before they run",
            ],
        },
    ]
