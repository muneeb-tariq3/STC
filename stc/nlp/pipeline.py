"""The layered intent resolver.

Five layers, tried in order, each cheaper than the one below it. The point is
not cleverness — it is that **the model is the last resort, not the first**. On
the baseline machine an escalation costs 15-40 seconds and about 1.7 GB of
resident memory; layers 1 to 4 cost microseconds and nothing.

    L1  exact       the existing rule set, unchanged            ~0.1 ms
    L2  keyword     verb + object over a closed vocabulary      ~0.2 ms
    L3  fuzzy       the same, tolerant of typos                 ~1 ms
    L4  slots       dates, priorities, targets, titles          ~1 ms
    L5  model       only what the first four could not settle   15-40 s

Layer 1 is `DeterministicResolver` and is called, not reimplemented. Layers 2
and 3 exist because that resolver is deliberately strict: it matches phrasings
it is certain about and abstains otherwise, which is correct for a resolver
whose output is executed without review, and leaves "could you open chrome for
me please" unmatched. Normalization plus keyword matching resolves that
sentence without waking anything.

**Confidence is the safety mechanism and it is not advisory.** Every resolution
carries a score and a source, and `Decision` maps those onto execute / ask /
refuse. A fuzzy match good enough to open Chrome is not good enough to delete a
project, and the threshold moves with the risk of the action rather than being
one number for everything.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from stc.commands.intent import Intent
from stc.commands.normalizer import normalize as legacy_normalize
from stc.commands.resolver import DeterministicResolver
from stc.commands.vocabulary import SPECS, Action, RiskLevel
from stc.core.logging_setup import get_logger
from stc.models.command import CommandSource
from stc.nlp import entities as slots
from stc.nlp import fuzzy
from stc.nlp.text import normalize

_log = get_logger("nlp.pipeline")


class Layer(str, Enum):
    """Which layer settled the request. Reported, logged, and asserted on."""

    EXACT = "exact"
    KEYWORD = "keyword"
    FUZZY = "fuzzy"
    SLOTS = "slots"
    MODEL = "model"
    NONE = "none"


class Decision(str, Enum):
    EXECUTE = "execute"
    """Confident enough to run without asking."""

    CLARIFY = "clarify"
    """Understood the shape, not the specifics. Ask one question."""

    REFUSE = "refuse"
    """Not understood well enough to act on at all."""


# Confidence a resolution must reach before it runs unattended. Two figures,
# because the cost of being wrong is not uniform: creating a task that was not
# wanted is an annoyance and deleting a project that was not named is not.
EXECUTE_THRESHOLD = 0.75
DESTRUCTIVE_THRESHOLD = 0.95
CLARIFY_THRESHOLD = 0.45

UNVERIFIED_TARGET_CONFIDENCE = 0.5
"""What a perfectly-parsed command naming an unknown application is worth.

Above `CLARIFY_THRESHOLD` so the user is asked rather than ignored, and well
below the execute bar so nothing is attempted against a name that matches
nothing installed."""
"""Below this there is nothing worth asking about — a clarifying question
built from a guess this poor is noise."""

# Layer scores. A deterministic rule match is certain by construction; the
# others are penalised for the kind of inference they had to do.
LAYER_CONFIDENCE = {
    Layer.EXACT: 1.0,
    Layer.KEYWORD: 0.9,
    Layer.FUZZY: 0.78,
    Layer.SLOTS: 0.7,
}

# --- layer 2: the keyword vocabulary -----------------------------------------
# Verb phrases that identify an action, longest first so "mark as done" wins
# over "mark". Every entry maps to an `Action` the dispatcher already handles;
# nothing here invents behaviour.
VERB_PHRASES: dict[str, tuple[str, ...]] = {
    Action.CREATE_TASK.value: (
        "add a task", "add task", "create a task", "create task", "new task",
        "make a task", "remind me to", "i need to", "i have to", "todo",
        "put on my list", "add to my list",
    ),
    Action.COMPLETE_TASK.value: (
        "mark as done", "mark done", "complete task", "finish task",
        "tick off", "check off", "mark complete", "is done", "finished",
    ),
    Action.DELETE_TASK.value: (
        "delete task", "remove task", "delete the task", "remove the task",
        "get rid of the task", "cancel the task",
    ),
    Action.UPDATE_TASK.value: (
        "update task", "change task", "edit task", "rename task",
        "move task", "reschedule task",
    ),
    Action.LIST_TASKS.value: (
        "list tasks", "show tasks", "show my tasks", "what tasks",
        "my tasks", "todo list", "what do i have", "what is on my plate",
        "pending tasks", "outstanding tasks",
    ),
    Action.SCHEDULE_TASK.value: (
        "schedule task", "reschedule", "move the deadline", "push back",
        "due date",
    ),
    Action.CREATE_PROJECT.value: (
        "create a project", "create project", "new project", "add a project",
        "start a project", "set up a project",
    ),
    Action.DELETE_PROJECT.value: (
        "delete project", "remove project", "delete the project",
    ),
    Action.UPDATE_PROJECT.value: ("update project", "rename project", "edit project"),
    Action.LIST_PROJECTS.value: (
        "list projects", "show projects", "my projects", "what projects",
        "active projects",
    ),
    Action.CREATE_NOTE.value: (
        "add a note", "create a note", "new note", "note that", "write down",
        "make a note",
    ),
    Action.DELETE_NOTE.value: ("delete note", "remove note"),
    Action.UPDATE_NOTE.value: ("update note", "edit note"),
    Action.CREATE_EVENT.value: (
        "schedule a meeting", "add an event", "create an event", "new event",
        "put in the calendar", "book a", "schedule a call", "add a meeting",
        "add to my calendar", "schedule an appointment",
    ),
    Action.DELETE_EVENT.value: ("delete event", "cancel the meeting", "remove event"),
    Action.UPDATE_EVENT.value: ("update event", "move the meeting", "reschedule the meeting"),
    Action.OPEN_APPLICATION.value: (
        "open", "launch", "start", "run", "bring up", "fire up", "load up",
    ),
    Action.CLOSE_APPLICATION.value: (
        "close", "quit", "exit", "kill", "shut down", "stop",
    ),
    Action.OPEN_FOLDER.value: ("open folder", "show folder", "browse to"),
    Action.OPEN_FILE.value: ("open file", "open the file"),
    Action.OPEN_URL.value: ("go to", "open url", "visit", "browse to"),
    Action.WEB_SEARCH.value: (
        "search the web", "search for", "google", "look up", "search online",
        "find online", "web search",
    ),
    Action.SEARCH.value: ("search", "find", "look for"),
    Action.NAVIGATE.value: ("go to", "open the", "show me the", "switch to", "take me to"),
    Action.CHANGE_SETTING.value: (
        "change setting", "turn on", "turn off", "enable", "disable", "set the",
    ),
    Action.LIST_OPERATIONS.value: ("list operations", "show operations"),
    Action.CREATE_RESOURCE.value: ("save this link", "add a resource", "bookmark"),
}

# Layer 2b: the compositional table. The phrases above cover common wordings;
# this covers the combinatorial rest, where a verb and an object noun appear in
# one sentence with arbitrary words between them. "delete the budget task" is
# the case that motivated it: no phrase above is a substring of it, and fuzzing
# the whole clause matched UPDATE_TASK at 0.41 -- a wrong action arrived at
# confidently enough to be worth refusing, which is not the same as being right.
VERB_FAMILIES: dict[str, tuple[str, ...]] = {
    "create": ("add", "create", "new", "make", "start", "set up", "schedule", "book"),
    "delete": ("delete", "remove", "drop", "discard", "cancel"),
    "update": ("update", "change", "edit", "rename", "modify", "move", "reschedule"),
    "complete": ("complete", "finish", "done", "tick", "mark"),
    "list": ("list", "show", "display", "what", "which", "view"),
    "open": ("open", "launch", "run", "bring", "load"),
    "close": ("close", "quit", "exit", "kill", "terminate", "shut"),
    "search": ("search", "find", "google", "lookup"),
}

OBJECT_NOUNS: dict[str, tuple[str, ...]] = {
    "task": ("task", "tasks", "todo", "todos", "reminder", "reminders"),
    "project": ("project", "projects"),
    "note": ("note", "notes"),
    "event": ("event", "events", "meeting", "meetings", "appointment"),
    "resource": ("resource", "resources", "bookmark"),
    "operation": ("operation", "operations"),
    "application": ("app", "apps", "application", "applications", "program"),
    "file": ("file", "document"),
    "folder": ("folder", "directory"),
}

# (verb family, object) -> an action the dispatcher already handles. Nothing
# here invents behaviour; every value is an existing enum member.
COMPOSITIONS: dict[tuple[str, str], str] = {
    ("create", "task"): Action.CREATE_TASK.value,
    ("delete", "task"): Action.DELETE_TASK.value,
    ("update", "task"): Action.UPDATE_TASK.value,
    ("complete", "task"): Action.COMPLETE_TASK.value,
    ("list", "task"): Action.LIST_TASKS.value,
    ("create", "project"): Action.CREATE_PROJECT.value,
    ("delete", "project"): Action.DELETE_PROJECT.value,
    ("update", "project"): Action.UPDATE_PROJECT.value,
    ("list", "project"): Action.LIST_PROJECTS.value,
    ("create", "note"): Action.CREATE_NOTE.value,
    ("delete", "note"): Action.DELETE_NOTE.value,
    ("update", "note"): Action.UPDATE_NOTE.value,
    ("create", "event"): Action.CREATE_EVENT.value,
    ("delete", "event"): Action.DELETE_EVENT.value,
    ("update", "event"): Action.UPDATE_EVENT.value,
    ("create", "resource"): Action.CREATE_RESOURCE.value,
    ("delete", "resource"): Action.DELETE_RESOURCE.value,
    ("update", "resource"): Action.UPDATE_RESOURCE.value,
    ("create", "operation"): Action.CREATE_OPERATION.value,
    ("delete", "operation"): Action.DELETE_OPERATION.value,
    ("update", "operation"): Action.UPDATE_OPERATION.value,
    ("list", "operation"): Action.LIST_OPERATIONS.value,
    ("open", "application"): Action.OPEN_APPLICATION.value,
    ("close", "application"): Action.CLOSE_APPLICATION.value,
    ("open", "file"): Action.OPEN_FILE.value,
    ("open", "folder"): Action.OPEN_FOLDER.value,
}

# Verbs that identify an action alone, when no object noun is present.
BARE_VERBS: dict[str, str] = {
    "open": Action.OPEN_APPLICATION.value,
    "close": Action.CLOSE_APPLICATION.value,
    "search": Action.WEB_SEARCH.value,
}

# Slots that hold "the thing being acted on", in the order a spec's required
# list is searched. Which one an action uses is the vocabulary's business, not
# this module's -- CREATE_TASK wants `title`, DELETE_TASK wants `task`, and
# hard-coding either here is how the two drift apart.
NAME_SLOTS = ("title", "name", "task", "project", "note", "event", "query", "target")

# Nouns that disambiguate an overloaded verb. "open" alone is ambiguous;
# "open the tasks page" is not.
PAGE_NOUNS = (
    "dashboard", "home", "assistant", "chatbot", "commands", "projects",
    "tasks", "calendar", "operations", "applications", "resources", "notes",
    "activity", "notifications", "search", "settings",
)


@dataclass(slots=True)
class Resolution:
    """What the pipeline concluded, and how far it had to go to conclude it."""

    action: Action = Action.UNKNOWN
    entities: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    layer: Layer = Layer.NONE
    needs_model: bool = False
    """True when the layers below the model could not settle it."""

    clarification: str = ""
    """A question to ask, when the decision is CLARIFY."""

    normalized: str = ""
    raw: str = ""
    remainder: str = ""
    """Unaccounted-for text, handed to the model when one is needed."""

    known_slots: list[str] = field(default_factory=list)
    corrections: list[dict[str, Any]] = field(default_factory=list)
    """Fuzzy substitutions made, so the UI can say "I read that as ...". A
    correction the user cannot see is a correction they cannot dispute."""

    @property
    def resolved(self) -> bool:
        return self.action is not Action.UNKNOWN

    @property
    def risk(self) -> RiskLevel:
        spec = SPECS.get(self.action)
        return spec.risk if spec else RiskLevel.SAFE

    def decision(self) -> Decision:
        """Execute, ask, or refuse — from confidence and risk together."""
        if not self.resolved:
            return Decision.REFUSE
        spec = SPECS.get(self.action)
        destructive = bool(spec and (spec.confirm or spec.risk is RiskLevel.DESTRUCTIVE))
        threshold = DESTRUCTIVE_THRESHOLD if destructive else EXECUTE_THRESHOLD
        if self.confidence >= threshold:
            return Decision.EXECUTE
        if self.confidence >= CLARIFY_THRESHOLD:
            return Decision.CLARIFY
        return Decision.REFUSE

    def to_intent(self, *, input_mode=None) -> Intent:
        """Hand the resolution to the existing pipeline as an `Intent`.

        The source is mapped honestly: only a model-derived resolution claims
        `MODEL`, because the validator applies a confidence floor to those and
        prunes their entities harder. Claiming `DETERMINISTIC` for a fuzzy
        match would buy laxer checking by lying about provenance.
        """
        source = (
            CommandSource.MODEL if self.layer is Layer.MODEL
            else CommandSource.DETERMINISTIC
        )
        intent = Intent(
            action=self.action,
            entities=dict(self.entities),
            confidence=self.confidence,
            source=source,
            raw_input=self.raw,
            normalized=self.normalized,
        )
        if input_mode is not None:
            intent.input_mode = input_mode
        return intent

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.action.value,
            "entities": self.entities,
            "confidence": round(self.confidence, 3),
            "source": self.layer.value.upper(),
            "decision": self.decision().value,
            "needsModel": self.needs_model,
            "corrections": self.corrections,
            "clarification": self.clarification,
        }


class NlpPipeline:
    """Layers 1-4. Layer 5 is the caller's business."""

    def __init__(
        self,
        resolver: DeterministicResolver | None = None,
        vocabulary: VocabularySource | None = None,
    ) -> None:
        self._resolver = resolver or DeterministicResolver()
        self._vocabulary = vocabulary or VocabularySource()
        # Longest phrase first: "mark as done" must beat "mark", and
        # "add a task" must beat the "add" that is not even in the table.
        self._phrases = sorted(
            ((phrase, action) for action, group in VERB_PHRASES.items() for phrase in group),
            key=lambda pair: len(pair[0]),
            reverse=True,
        )

    def resolve(
        self, text: str, *, now: datetime | None = None
    ) -> Resolution:
        """Run every local layer and report where it got to."""
        raw = text or ""
        if not raw.strip():
            return Resolution(raw=raw)

        prepared = normalize(raw)
        legacy = legacy_normalize(raw)

        # --- layer 1 ---------------------------------------------------------
        # The existing rules, on both renderings. The aggressive normalization
        # strips politeness the old normalizer keeps, so a sentence the strict
        # resolver refused in one form frequently matches in the other.
        # Most-normalized first. The aggressive pass strips the politeness
        # the legacy normalizer keeps, and trying the legacy rendering first
        # produced targets like "google chrome for me" -- a rule matched, so
        # nothing downstream ever got the chance to clean it up.
        for candidate in (prepared.text, prepared.plain, legacy):
            intent = self._resolver.resolve(candidate, raw_input=raw)
            if intent is not None and intent.action is not Action.UNKNOWN:
                resolution = Resolution(
                    action=intent.action,
                    entities=dict(intent.entities),
                    confidence=LAYER_CONFIDENCE[Layer.EXACT],
                    layer=Layer.EXACT,
                    normalized=candidate,
                    raw=raw,
                )
                self._verify_application(resolution)
                return resolution

        # --- layers 2 and 3 --------------------------------------------------
        action, layer, score, corrections = self._match_action(prepared.text)

        # --- layer 4 ---------------------------------------------------------
        extraction = slots.extract(
            prepared, now=now, known_projects=self._vocabulary.projects()
        )

        if action is None:
            # Nothing recognised the verb. The slots may still be useful to a
            # model, so they travel with the unresolved result rather than
            # being thrown away and extracted again downstream.
            return Resolution(
                entities=extraction.entities,
                confidence=0.0,
                layer=Layer.NONE,
                needs_model=True,
                normalized=prepared.text,
                raw=raw,
                remainder=extraction.remainder,
                known_slots=extraction.consumed,
                corrections=corrections,
            )

        entities = dict(extraction.entities)
        resolved_action = Action(action)
        self._fill_action_slots(resolved_action, entities, extraction, prepared, raw, corrections)

        spec = SPECS.get(resolved_action)
        missing = [name for name in (spec.required if spec else ()) if not entities.get(name)]
        confidence = score
        if missing:
            # A recognised verb with a missing required slot is not a failure
            # of recognition -- it is a question. Confidence is reduced so the
            # decision becomes CLARIFY rather than EXECUTE, and the model is
            # asked only when the gap is one the rules cannot close.
            confidence *= 0.6

        resolution = Resolution(
            action=resolved_action,
            entities=entities,
            confidence=round(confidence, 3),
            layer=layer,
            needs_model=bool(missing) and confidence < CLARIFY_THRESHOLD,
            clarification=self._question_for(resolved_action, missing),
            normalized=prepared.text,
            raw=raw,
            remainder=extraction.remainder,
            known_slots=extraction.consumed,
            corrections=corrections,
        )
        # Every path, not just the exact one. A keyword match is just as
        # certain about the grammar and just as ignorant of whether the thing
        # it names exists.
        self._verify_application(resolution)
        return resolution

    def _verify_application(self, resolution: Resolution) -> None:
        """Downgrade an app command whose target is not installed.

        A rule matching "bring up X" is certain about the *grammar* and knows
        nothing about X. "Could you bring up that browser I use for Google?"
        matched perfectly and produced a target of "that browser I use for
        Google", which no machine has installed -- and at rule confidence it
        would have been executed, failed, and reported as "I couldn't find an
        application called that".

        Checking the name against what is actually installed turns that into
        the honest outcome: not confident, so ask or escalate. When no
        application list is available the reading stands, because an unknown
        list is not evidence of absence.
        """
        if resolution.action not in (Action.OPEN_APPLICATION, Action.CLOSE_APPLICATION):
            return
        installed = self._vocabulary.applications()
        if not installed:
            return

        spec = SPECS.get(resolution.action)
        target = ""
        for slot in NAME_SLOTS:
            if spec and slot in spec.known_entities and resolution.entities.get(slot):
                target = str(resolution.entities[slot])
                break
        if not target:
            return

        expanded = fuzzy.expand_alias(target)
        match = fuzzy.suggest(expanded, installed)
        if match is not None:
            return

        resolution.confidence = UNVERIFIED_TARGET_CONFIDENCE
        resolution.needs_model = True
        resolution.clarification = (
            f"I couldn't find an application called “{target}”. "
            "Which one did you mean?"
        )

    # --- layer 2 / 3 ---------------------------------------------------------

    def _match_action(
        self, text: str
    ) -> tuple[str | None, Layer, float, list[dict[str, Any]]]:
        """Identify the action: phrases, then composition, then fuzz."""
        corrections: list[dict[str, Any]] = []
        if not text:
            return None, Layer.NONE, 0.0, corrections

        # --- 2a: a known multi-word phrase, longest first --------------------
        for phrase, action in self._phrases:
            if phrase in text:
                return action, Layer.KEYWORD, LAYER_CONFIDENCE[Layer.KEYWORD], corrections

        words = text.split()

        # --- 2b: a verb and an object noun, exactly --------------------------
        verb = self._find_verb(words)
        noun = self._find_noun(words)
        if verb and noun:
            action = COMPOSITIONS.get((verb, noun))
            if action:
                return action, Layer.KEYWORD, LAYER_CONFIDENCE[Layer.KEYWORD], corrections
        if verb and not noun and verb in BARE_VERBS:
            return BARE_VERBS[verb], Layer.KEYWORD, LAYER_CONFIDENCE[Layer.KEYWORD], corrections

        # --- 3: the same, tolerating typos -----------------------------------
        # Corrected token by token rather than clause by clause. Fuzzing a
        # whole clause against a large phrase table matches almost anything;
        # fuzzing one short word against one short closed list is a question
        # with an answer.
        fuzzy_verb, verb_score, verb_from = self._fuzzy_verb(words)
        fuzzy_noun, noun_score, noun_from = self._fuzzy_noun(words)

        if fuzzy_verb and fuzzy_noun:
            action = COMPOSITIONS.get((fuzzy_verb, fuzzy_noun))
            if action:
                self._note_correction(corrections, verb_from, fuzzy_verb, verb_score, "verb")
                self._note_correction(corrections, noun_from, fuzzy_noun, noun_score, "object")
                score = min(verb_score, noun_score) * LAYER_CONFIDENCE[Layer.FUZZY]
                return action, Layer.FUZZY, score, corrections

        if fuzzy_verb in BARE_VERBS and verb_score > 0:
            self._note_correction(corrections, verb_from, fuzzy_verb, verb_score, "verb")
            return (
                BARE_VERBS[fuzzy_verb], Layer.FUZZY,
                verb_score * LAYER_CONFIDENCE[Layer.FUZZY], corrections,
            )

        return None, Layer.NONE, 0.0, corrections

    @staticmethod
    def _note_correction(
        corrections: list[dict[str, Any]], source: str, target: str,
        score: float, field_name: str,
    ) -> None:
        """Record a substitution the user should be able to see and dispute."""
        if source and source.lower() != target.lower():
            corrections.append({
                "from": source, "to": target,
                "score": round(score, 3), "field": field_name,
            })

    def _find_verb(self, words: list[str]) -> str:
        """The first verb family named in the sentence, exactly."""
        joined = " ".join(words)
        for family, verbs in VERB_FAMILIES.items():
            for verb in verbs:
                if " " in verb:
                    if verb in joined:
                        return family
                elif verb in words:
                    return family
        return ""

    def _find_noun(self, words: list[str]) -> str:
        for noun_type, nouns in OBJECT_NOUNS.items():
            if any(noun in words for noun in nouns):
                return noun_type
        return ""

    def _fuzzy_verb(self, words: list[str]) -> tuple[str, float, str]:
        """Correct a mistyped verb against the verb lexicon.

        Only the first three words are considered: an instruction puts its verb
        at the front, and scanning a whole sentence turns any word that rhymes
        with "delete" into a deletion.
        """
        flat = [(verb, family) for family, verbs in VERB_FAMILIES.items()
                for verb in verbs if " " not in verb]
        best: tuple[str, float, str] = ("", 0.0, "")
        for word in words[:3]:
            if len(word) < fuzzy.MIN_LENGTH:
                continue
            match = fuzzy.suggest(word, [verb for verb, _ in flat])
            if match is not None and match.score > best[1]:
                family = next(f for v, f in flat if v == match.value)
                best = (family, match.score, word)
        return best

    def _fuzzy_noun(self, words: list[str]) -> tuple[str, float, str]:
        flat = [(noun, kind) for kind, nouns in OBJECT_NOUNS.items() for noun in nouns]
        best: tuple[str, float, str] = ("", 0.0, "")
        for word in words:
            if len(word) < fuzzy.MIN_LENGTH:
                continue
            match = fuzzy.suggest(word, [noun for noun, _ in flat])
            if match is not None and match.score > best[1]:
                kind = next(k for n, k in flat if n == match.value)
                best = (kind, match.score, word)
        return best

    # --- layer 4 -------------------------------------------------------------

    def _fill_action_slots(
        self,
        action: Action,
        entities: dict[str, Any],
        extraction: slots.Extraction,
        prepared,
        raw: str,
        corrections: list[dict[str, Any]],
    ) -> None:
        """Map the leftover text onto whichever slot this action needs.

        The same remainder means different things to different actions: for
        CREATE_TASK it is a title, for OPEN_APPLICATION it is a program name
        that should be fuzzy-matched against what is installed, and for
        WEB_SEARCH it is the query verbatim.
        """
        spec = SPECS.get(action)
        if spec is None:
            return

        remainder = slots.title_from(extraction, raw)
        if not remainder:
            return
        # Tokens the fuzzy layer already consumed as the verb or the object
        # noun. They are misspelled, so the exact stripper below cannot see
        # them -- without this, "creat a projct called Website Refresh"
        # names a project "creat a projct called Website Refresh".
        remainder = self._drop_corrected(remainder, corrections)

        if action in (Action.OPEN_APPLICATION, Action.CLOSE_APPLICATION):
            name = self._strip_verb(remainder)
            applications = self._vocabulary.applications()
            expanded = fuzzy.expand_alias(name)
            resolved = expanded
            if applications:
                # Destructive-adjacent: closing the wrong program loses work,
                # so the match has to be a good one.
                strict = action is Action.CLOSE_APPLICATION
                match = fuzzy.suggest(expanded, applications, strict=strict)
                if match is not None:
                    self._note_correction(
                        corrections, name, match.value, match.score, "name"
                    )
                    resolved = match.value
            self._set_named(entities, spec, resolved)
            return

        if action is Action.NAVIGATE:
            page = self._strip_verb(remainder).lower()
            match = fuzzy.suggest(page, list(PAGE_NOUNS))
            if match is not None:
                self._set_named(entities, spec, match.value)
            return

        if action in (Action.WEB_SEARCH, Action.SEARCH):
            self._set_named(entities, spec, self._strip_verb(remainder))
            return

        if action is Action.OPEN_URL and "url" in extraction.entities:
            entities.setdefault("url", extraction.entities["url"])
            return

        if action in (Action.OPEN_FILE, Action.OPEN_FOLDER):
            target = (
                extraction.entities.get("path")
                or extraction.entities.get("filename")
                or self._strip_verb(remainder)
            )
            entities.setdefault("path", target)
            return

        # Everything else that names something. The slot is chosen from the
        # spec -- required first, then optional -- so the pipeline follows the
        # vocabulary rather than a second list that has to be kept in step
        # with it. DELETE_TASK declares `task`, CREATE_TASK declares `title`,
        # and neither name is written down here.
        self._set_named(entities, spec, self._strip_verb(remainder))

    @staticmethod
    def _set_named(entities: dict[str, Any], spec: Any, value: str) -> None:
        """Put `value` in whichever slot this action actually declares.

        Required slots first, then optional. The names are read from the spec
        rather than written down here, because they genuinely differ per
        action -- CREATE_TASK takes `title`, DELETE_TASK takes `task`,
        OPEN_APPLICATION takes `target` -- and a second list of them in this
        module is a second list to keep in step. Filling the wrong slot is not
        a cosmetic error: the required one stays empty, the confidence penalty
        for a missing slot applies, and a perfectly understood command drops
        from execute to clarify.
        """
        if not value:
            return
        for slot in NAME_SLOTS:
            if slot in spec.required:
                entities.setdefault(slot, value)
                return

        # No *required* name slot means this action does not take a subject --
        # LIST_TASKS is the clearest case. Filling one of its optional slots
        # from leftover words turned "what tasks are pending" into a request
        # for tasks in a project called "are pending". Left-over text on an
        # argument-less action is conversational padding, not an argument.

    @staticmethod
    def _drop_corrected(text: str, corrections: list[dict[str, Any]]) -> str:
        """Remove the misspelled words the matcher already interpreted."""
        result = text
        for correction in corrections:
            source = str(correction.get("from", ""))
            if not source:
                continue
            import re as _re

            result = _re.sub(
                rf"(?i)\b{_re.escape(source)}\b", " ", result
            )
        return " ".join(result.split())

    def _strip_verb(self, text: str) -> str:
        """Remove command scaffolding from an extracted value.

        Runs after the action is known, so every word it removes is one the
        matcher already *used*. Leaving them in is how "delete the budget task"
        produced the title "delete the budget task", which then matched nothing
        in the database.
        """
        result = text.strip(" ,.:-")
        lowered = result.lower()

        for phrase, _ in self._phrases:
            if lowered.startswith(phrase):
                result = result[len(phrase):].strip(" ,.:-") or result
                break

        words = result.split()
        verbs = {v for group in VERB_FAMILIES.values() for v in group if " " not in v}
        nouns = {n for group in OBJECT_NOUNS.values() for n in group}
        determiners = ("the", "a", "an", "my", "that", "this", "some")
        connectors = ("called", "named", "titled", "to", "for", "as", "about")

        if words and words[0].lower() in verbs:
            words = words[1:]
        while words and words[0].lower() in determiners:
            words = words[1:]
        # An object noun at either end was consumed by the matcher; one in the
        # middle is part of what the user is naming and stays.
        while words and words[-1].lower() in nouns:
            words = words[:-1]
        while words and words[0].lower() in nouns:
            words = words[1:]
        while words and words[0].lower() in connectors + determiners:
            words = words[1:]

        return " ".join(words).strip(" ,.:-") or result

    @staticmethod
    def _question_for(action: Action, missing: list[str]) -> str:
        if not missing:
            return ""
        readable = {
            "title": "what it should be called",
            "name": "which one",
            "query": "what to search for",
            "page": "which page",
            "path": "which file or folder",
            "url": "which address",
            "date": "which day",
            "time": "what time",
        }
        parts = [readable.get(slot, slot) for slot in missing]
        return f"I can do that — I just need {' and '.join(parts)}."


class VocabularySource:
    """Where the fuzzy matcher's candidate lists come from.

    A seam rather than a hard dependency: the pipeline lives below the service
    layer and may not reach a repository, so whoever constructs it supplies
    callables that can. The default returns nothing, which degrades the fuzzy
    layer to alias expansion and leaves every other layer working.
    """

    def __init__(
        self,
        applications=None,
        projects=None,
        tasks=None,
    ) -> None:
        self._applications = applications
        self._projects = projects
        self._tasks = tasks

    def applications(self) -> list[str]:
        return self._safe(self._applications)

    def projects(self) -> list[str]:
        return self._safe(self._projects)

    def tasks(self) -> list[str]:
        return self._safe(self._tasks)

    @staticmethod
    def _safe(source) -> list[str]:
        """A vocabulary lookup must never be the reason a command fails."""
        if source is None:
            return []
        try:
            return [str(item) for item in source() if item]
        except Exception:
            _log.exception("Vocabulary lookup failed; continuing without it")
            return []
