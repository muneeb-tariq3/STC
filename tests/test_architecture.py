"""Architecture guard tests.

The layering rules in docs/ARCHITECTURE.md are only real if something checks
them. These tests fail the build when a dependency starts pointing the wrong
way, when SQL escapes the repository layer, or when a forbidden technology
appears — the mistakes that are cheap to prevent and expensive to unwind.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

STC = Path(__file__).resolve().parents[1] / "stc"
UI = Path(__file__).resolve().parents[1] / "ui"


def python_files(package: str = "") -> list[Path]:
    return sorted((STC / package if package else STC).rglob("*.py"))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# --- layering ---------------------------------------------------------------

# A layer may not import from any layer above it.
FORBIDDEN_IMPORTS = {
    "core": ("stc.services", "stc.repositories", "stc.bridge", "stc.db",
             "stc.commands", "stc.intelligence", "stc.voice", "stc.winint"),
    "models": ("stc.services", "stc.repositories", "stc.bridge", "stc.db"),
    "repositories": ("stc.services", "stc.bridge"),
    "services": ("stc.bridge",),
    "intelligence": ("stc.services", "stc.repositories", "stc.db",
                     "stc.bridge", "stc.winint"),
    # `runtime` sits below `intelligence`, which imports the resource policy.
    # Listing it is not bookkeeping: importing `stc.intelligence` from here
    # produced a real import cycle that only surfaced depending on which
    # module a test happened to import first.
    "runtime": ("stc.services", "stc.repositories", "stc.db", "stc.bridge",
                "stc.intelligence", "stc.voice", "stc.commands"),
    # `nlp` is the local language layer. It may read the command vocabulary
    # and the normalizer -- that is the whole point, since it resolves into
    # the existing action set -- and may reach nothing that holds state. Its
    # fuzzy-matching candidate lists arrive as callables through
    # `VocabularySource`, injected by the composition root, precisely so this
    # rule can stay absolute.
    "nlp": ("stc.services", "stc.repositories", "stc.db", "stc.bridge",
            "stc.intelligence", "stc.voice", "stc.winint"),
    # `research` is the web search subsystem: query planning, providers, the
    # headless browser, extraction and ranking. It sits beside `nlp`, below the
    # services, and the two entries that matter most are `stc.intelligence` and
    # `stc.commands` -- search consults no model and resolves nothing into an
    # action.
    "research": ("stc.services", "stc.repositories", "stc.db", "stc.bridge",
                 "stc.intelligence", "stc.voice", "stc.commands", "stc.winint",
                 "stc.nlp"),
    "voice": ("stc.services", "stc.repositories", "stc.db", "stc.bridge"),
    "winint": ("stc.services", "stc.repositories", "stc.db", "stc.bridge"),
}


@pytest.mark.parametrize("layer,banned", sorted(FORBIDDEN_IMPORTS.items()))
def test_layer_does_not_import_upward(layer: str, banned: tuple[str, ...]):
    violations = []
    for path in python_files(layer):
        source = read(path)
        for module in banned:
            if re.search(rf"^\s*(?:from|import)\s+{re.escape(module)}\b", source, re.M):
                violations.append(f"{path.name} imports {module}")
    assert not violations, f"stc/{layer}/ imports upward: {violations}"


def test_only_bridge_and_app_import_qt():
    """Qt must not leak into the application core.

    `core/logging_setup.py` is the one exception: it installs the Qt message
    handler behind a function-local import, so the core stays importable with
    no Qt present.
    """
    allowed = {"app.py", "logging_setup.py"}
    violations = [
        path.relative_to(STC).as_posix()
        for path in python_files()
        if not path.relative_to(STC).as_posix().startswith("bridge/")
        and path.name not in allowed
        and re.search(r"^\s*(?:from|import)\s+PySide6", read(path), re.M)
    ]
    assert not violations, f"Qt imported outside the bridge: {violations}"


def test_sql_lives_only_in_repositories():
    """`backup_service` is the sole exception — whole-table export/import."""
    allowed_prefixes = ("repositories/", "db/")
    allowed_files = {"services/backup_service.py"}
    sql = re.compile(r"\b(SELECT\s|INSERT\s+INTO\s|UPDATE\s+\w+\s+SET\s|DELETE\s+FROM\s)", re.I)

    violations = []
    for path in python_files():
        rel = path.relative_to(STC).as_posix()
        if rel.startswith(allowed_prefixes) or rel in allowed_files:
            continue
        if sql.search(read(path)):
            violations.append(rel)
    assert not violations, f"SQL outside the repository layer: {violations}"


# --- forbidden technology ---------------------------------------------------

BANNED_MODULES = (
    "flask", "django", "fastapi", "starlette", "uvicorn", "aiohttp",
    "requests", "httpx", "firebase_admin", "supabase",
    "openai", "anthropic", "google.generativeai", "cohere", "transformers",
)


def test_no_forbidden_technology():
    violations = []
    for path in python_files():
        source = read(path).lower()
        for module in BANNED_MODULES:
            if re.search(rf"^\s*(?:from|import)\s+{re.escape(module)}\b", source, re.M):
                violations.append(f"{path.relative_to(STC)} imports {module}")
    assert not violations, f"Forbidden technology: {violations}"


def test_the_application_opens_no_sockets_of_its_own():
    """No HTTP client, anywhere -- the search subsystem included.

    Search reads the web, and it does so through exactly one door: a headless
    Chromium instance driven by `stc/research/browser.py`. Nothing in STC
    constructs a socket, a urllib opener or an HTTP client, so "what can STC
    send, and where" has one answer, in one file.
    """
    network = re.compile(r"\b(urllib\.request|urlopen|socket\.socket|http\.client)\b")
    violations = [
        path.relative_to(STC).as_posix()
        for path in python_files()
        if network.search(read(path))
    ]
    assert not violations, f"Direct network access inside the application: {violations}"


def test_only_the_search_browser_drives_a_browser():
    """Browser automation is reachable from one module and no other.

    The guest browser is the subsystem's single privilege -- it can fetch a
    page -- and confining the import is what keeps that privilege auditable. A
    provider, an adapter or a service that could open a page of its own would
    be a place where a page could be opened without the limits, the URL check
    and the isolation that file guarantees.
    """
    allowed = {"research/browser.py"}
    violations = [
        path.relative_to(STC).as_posix()
        for path in python_files()
        if path.relative_to(STC).as_posix() not in allowed
        and re.search(r"^\s*(?:from|import)\s+playwright\b", read(path), re.M)
    ]
    assert not violations, f"Browser automation outside the search browser: {violations}"


def test_search_consults_no_model():
    """The no-AI rule for Web and Deep Search, checked rather than promised.

    Every stage of a search -- planning, source selection, extraction, ranking,
    de-duplication, grouping -- is deterministic local code. This asserts the
    part a test can: nothing in the subsystem, its service or its bridge can
    reach a model at all.
    """
    banned = ("stc.intelligence", "llama_cpp", "transformers", "torch", "openai")
    modules = list(python_files("research"))
    modules += [
        STC / "services" / "research_service.py",
        STC / "bridge" / "research_bridge.py",
    ]
    violations = []
    for path in modules:
        source = read(path)
        for module in banned:
            if re.search(rf"^\s*(?:from|import)\s+{re.escape(module)}\b", source, re.M):
                violations.append(f"{path.name} imports {module}")
    assert not violations, f"a model reached the search subsystem: {violations}"

    for path in modules:
        lowered = read(path).lower()
        for fragment in ("qwen", "deepseek", "gguf", "llama"):
            assert fragment not in lowered, f"{path.name} mentions {fragment}"


def test_no_shell_execution():
    dangerous = [
        (re.compile(r"shell\s*=\s*True"), "shell=True"),
        (re.compile(r"\bos\.system\s*\("), "os.system"),
        (re.compile(r"\bos\.popen\s*\("), "os.popen"),
        (re.compile(r"(?<![.\w])eval\s*\("), "eval()"),
    ]
    violations = []
    for path in python_files():
        source = read(path)
        # Strip docstrings/comments: the winint docstring documents the ban.
        code = re.sub(r'"""[\s\S]*?"""|#.*', "", source)
        for pattern, label in dangerous:
            if pattern.search(code):
                violations.append(f"{path.relative_to(STC)}: {label}")
    assert not violations, f"Dangerous execution primitives: {violations}"


# --- vocabulary integrity ---------------------------------------------------

def test_no_unused_imports():
    """Cheap hygiene check; catches leftovers from refactors."""
    violations = []
    for path in python_files():
        source = read(path)
        tree = ast.parse(source, str(path))
        names: dict[str, int] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    names[alias.asname or alias.name.split(".")[0]] = node.lineno
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name != "*":
                        names[alias.asname or alias.name] = node.lineno

        body = "\n".join(
            line for line in source.splitlines()
            if not line.strip().startswith(("import ", "from "))
        )
        for name, lineno in names.items():
            if name == "annotations" or "noqa" in source.splitlines()[lineno - 1]:
                continue
            if not re.search(rf"\b{re.escape(name)}\b", body):
                violations.append(f"{path.relative_to(STC)}:{lineno} {name}")
    assert not violations, f"Unused imports: {violations}"


# --- QML --------------------------------------------------------------------

def test_qml_has_no_business_logic():
    """No SQL, no Python, no direct persistence from QML."""
    banned = re.compile(r"\b(SELECT\s+\*|INSERT\s+INTO|DELETE\s+FROM|Sql|XMLHttpRequest)\b")
    violations = [
        path.name for path in UI.rglob("*.qml") if banned.search(read(path))
    ]
    assert not violations, f"QML contains data-layer code: {violations}"


def test_qml_components_do_not_hardcode_colours():
    """Colours come from Theme. A raw hex in a component means the token set
    is missing something."""
    hex_colour = re.compile(r'"#[0-9a-fA-F]{6}"')
    allowed = {"Tokens.qml", "Theme.qml"}  # the token definitions themselves
    violations = []
    for path in (UI / "Stc" / "Components").rglob("*.qml"):
        if path.name in allowed:
            continue
        for match in hex_colour.finditer(read(path)):
            violations.append(f"{path.name}: {match.group(0)}")
    assert not violations, f"Hard-coded colours in components: {violations}"


def test_qml_components_do_not_shadow_item_properties():
    """Redeclaring a built-in like `enabled` shadows the base member.

    Qt warns about it at load time, and the consequence is subtle: `enabled`
    in particular stops propagating to children, so a "disabled" control keeps
    responding to the mouse. Same family of trap as the `on*` prefix below.
    """
    built_ins = (
        "enabled", "visible", "opacity", "x", "y", "z", "width", "height",
        "scale", "rotation", "clip", "focus", "activeFocus", "parent",
        "children", "data", "state", "states", "transitions", "anchors",
        "implicitWidth", "implicitHeight", "baselineOffset", "smooth",
        "antialiasing", "layer",
    )
    pattern = re.compile(
        rf"^\s*(?:readonly\s+|default\s+)?property\s+\w+\s+({'|'.join(built_ins)})\b", re.M
    )
    violations = []
    for path in UI.rglob("*.qml"):
        # The token singletons are plain QtObject trees — a `y` or `opacity`
        # there describes an elevation, and shadows nothing.
        if path.parent.name == "Theme":
            continue
        for match in pattern.finditer(read(path)):
            violations.append(f"{path.name}: {match.group(1)}")
    assert not violations, f"QML properties shadowing an Item member: {violations}"


def test_qml_property_names_avoid_the_on_prefix():
    """A property named `onFoo` is parsed as a signal handler and breaks the
    file. This bit the Material `on-*` colour roles once already."""
    bad = re.compile(r"property\s+\w+\s+on[A-Z]\w*")
    violations = []
    for path in UI.rglob("*.qml"):
        for match in bad.finditer(read(path)):
            violations.append(f"{path.name}: {match.group(0)}")
    assert not violations, f"Property names that QML reads as signal handlers: {violations}"


# --- the frontend never names a model ---------------------------------------

MODEL_NAME_FRAGMENTS = (
    "qwen", "deepseek", "gguf", "q4_k_m", "vosk-model", "distill",
)
"""Model identities. The list is deliberately about *which model*, not about
the machinery around it.

`llama-cpp-python` is not here, and the exception is worth stating: the
Settings page names it in the branch that only a source checkout can reach
(`App.isPackaged` is false), where the audience is a developer being told
which package to install. A packaged user never sees that string, and no
release build can render it."""


def test_qml_never_names_a_model():
    """Which model answers is not a fact the interface may state.

    Not a style rule. A name in the window is a name in a screenshot, in a
    support ticket, and in a user's mental model of what they are running --
    and STC reserves the right to change the model without that being a
    user-visible change. The names still exist in the registry, in the
    lifecycle log and in `ModelManager.describe()`, which is where somebody
    debugging one should find them.
    """
    violations = []
    for path in sorted(UI.rglob("*.qml")):
        lowered = read(path).lower()
        for fragment in MODEL_NAME_FRAGMENTS:
            if fragment in lowered:
                violations.append(f"{path.relative_to(UI).as_posix()} mentions {fragment}")
    assert not violations, f"the UI names a model: {violations}"


def test_the_status_a_bridge_publishes_carries_no_model_identity():
    """The boundary, checked at the boundary.

    `status()` is what crosses into QML; `describe()` is what does not. Keeping
    the split honest here means a future field added to the wrong one fails a
    test rather than quietly appearing in the window.
    """
    import inspect

    from stc.intelligence.model_manager import ModelManager

    source = inspect.getsource(ModelManager.status)
    for banned in ("modelId", "displayName", "quantization", "parameters",
                   "weightsPath", "descriptor.filename"):
        assert banned not in source, f"ModelManager.status() exposes {banned}"

    describe_source = inspect.getsource(ModelManager.describe)
    assert "modelId" in describe_source, (
        "the identity must still be recoverable somewhere for diagnostics"
    )


def test_the_chatbot_reaches_actions_only_through_the_injected_router():
    """The Chatbot now *executes*, and this is what keeps that safe.

    The earlier version of this test asserted the Chatbot could not act at
    all. It can, and the guarantee moved rather than weakened: it holds no
    dispatcher, no handler table and no Windows layer, so the single route
    from a chat message to a side effect is the `ActionExecutor` callable that
    `stc.app` binds to `CommandRouter.handle_intent`. That route runs the
    validator, the confirmation rule and the history row exactly as the
    Assistant's does.

    Import it directly and the guarantee is gone, which is why this fails the
    build rather than relying on anyone remembering.
    """
    forbidden = (
        "stc.commands.dispatcher", "stc.commands.router", "stc.commands.handlers",
        "stc.winint",
    )
    for module in ("stc/services/chat_service.py", "stc/bridge/chat_bridge.py"):
        source = read(STC.parent / module)
        for banned in forbidden:
            assert not re.search(
                rf"^\s*(?:from|import)\s+{re.escape(banned)}\b", source, re.M
            ), f"{module} imports {banned}"

    # And the seam is real: the executor is optional, and absent it the
    # service degrades to asking rather than to acting.
    import inspect

    from stc.services.chat_service import ChatService

    signature = inspect.signature(ChatService.__init__)
    assert signature.parameters["executor"].default is None, (
        "the executor must be injected, not constructed"
    )


def test_the_nlp_layer_holds_no_state_and_reaches_no_data():
    """Every layer below the model must be pure.

    The point of the NLP layer is that it is cheap and reproducible. A lookup
    against live data inside it would make it neither -- and would put a
    database read on the path of every keystroke that calls `preview`.
    """
    import inspect

    from stc.nlp.pipeline import NlpPipeline, VocabularySource

    source = inspect.getsource(NlpPipeline)
    for banned in ("Repository", "Database", "sqlite3", "Service("):
        assert banned not in source, f"NlpPipeline references {banned}"

    # Candidate lists are callables, and a failing one is survivable.
    broken = VocabularySource(applications=lambda: (_ for _ in ()).throw(RuntimeError()))
    assert broken.applications() == [], (
        "a vocabulary lookup that raises must not break resolution"
    )
