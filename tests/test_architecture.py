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


def test_application_never_reaches_the_network():
    """Only scripts/fetch_model.py may touch the network, and the app never
    calls it."""
    network = re.compile(r"\b(urllib\.request|urlopen|socket\.socket|http\.client)\b")
    violations = [
        path.relative_to(STC).as_posix()
        for path in python_files()
        if network.search(read(path))
    ]
    assert not violations, f"Network access inside the application: {violations}"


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
