# PyInstaller spec for Smart Titan Controls.
#
#   pyinstaller packaging/stc.spec --noconfirm
#
# Every path below is derived from `SPECPATH`, the directory holding this file,
# so the build works from any working directory. Resolving against the working
# directory instead would look correct and then fail, because PyInstaller
# resolves a relative script path against the spec's own directory.
#
# What is bundled, and what is deliberately not:
#
# * `ui/` and `assets/` ship as data. QML is parsed at runtime and the fonts are
#   registered from disk, so both must exist as real files beside the binary —
#   this is why the build is one-directory rather than one-file. A one-file
#   build would unpack ~200 MB to a temp directory on every launch, which on the
#   baseline machine's disk is several seconds the user pays for every time.
#
# * `stc/db/migrations/*.sql` ship as data too. The migrator reads them from the
#   filesystem, and losing them would leave a packaged build unable to create
#   its own database.
#
# * `llama_cpp` and `vosk` **are bundled**, but their model weights are not.
#   This is the one place where the source install and the packaged install
#   genuinely differ: someone running from source can `pip install` an extra,
#   and someone who ran an installer cannot. Leaving the runtimes out would
#   make AI and voice permanently unreachable in the shipped product, with the
#   Settings page cheerfully telling the user to run pip.
#
#   The cost is small and the split is deliberate:
#
#       llama-cpp-python   ~9 MB    runtime + ggml DLLs      bundled
#       vosk               ~52 MB   runtime + libvosk.dll    bundled
#       playwright         ~106 MB  runtime + node driver    bundled
#       Qwen3-1.7B GGUF    ~1.0 GB  weights                  NOT bundled
#       vosk-model-small   ~50 MB   acoustic model           NOT bundled
#       Chromium           ~150 MB  the browser itself       NOT bundled
#
#   Playwright follows the same rule as the other two and for the same reason:
#   the Search page's Web and Deep modes are a shipped feature, and a packaged
#   build that cannot ever run one is not shipping it. The *browser* stays out,
#   like the model weights: Chromium is downloaded once by
#   `python -m playwright install chromium` into the user's profile, and
#   `HeadlessBrowser.available()` reports honestly when it is absent.
#
#   The driver is the reason this costs 106 MB rather than 2: playwright is a
#   thin Python package in front of a bundled Node runtime, and without
#   `driver/package` beside it the module imports and then fails on first use.
#
#   Both models are user-supplied and live in the *data* directory
#   (`%LOCALAPPDATA%\SmartTitanControls\models`), not the install directory —
#   see `stc.core.paths`. A packaged STC with no models behaves exactly like a
#   source build with no models: the deterministic pipeline, and an honest
#   Settings page saying what is missing and where to put it.
#
# * The Qt modules STC never touches are excluded explicitly. PySide6 ships
#   WebEngine, 3D, Charts, Multimedia and more; without pruning, the build is
#   roughly three times the size for no gain.

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 — SPECPATH is injected by PyInstaller
APP_NAME = "Smart Titan Controls"

datas = [
    (str(ROOT / "ui"), "ui"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "stc" / "db" / "migrations"), "stc/db/migrations"),
]

# The repositories and services are resolved through the container by class
# reference, so PyInstaller's static analysis already sees them. The migration
# modules are the exception worth being explicit about.
hiddenimports = collect_submodules("stc.db")

# The optional runtimes are imported lazily *inside functions*, precisely so a
# machine without them still starts — which also means static analysis never
# sees them. They are named explicitly, along with their native libraries:
# llama.dll and ggml-*.dll for llama.cpp, libvosk.dll for Vosk.
#
# Named **module by module**, never `collect_submodules`. Both packages ship
# optional subpackages with enormous dependency graphs that STC does not touch:
#
#   llama_cpp.server      -> fastapi, uvicorn, starlette, pydantic
#   vosk.transcriber      -> srt, av (and its 62 MB of codec libraries)
#
# Collecting those once produced a 999 MB bundle containing torch (361 MB),
# OpenCV, transformers, django and selenium — none of which STC imports, and
# several of which the architecture explicitly forbids.
OPTIONAL_MODULES = {
    "llama_cpp": ["llama_cpp", "llama_cpp._internals", "llama_cpp.llama",
                  "llama_cpp.llama_cpp", "llama_cpp.llama_chat_format",
                  "llama_cpp.llama_grammar", "llama_cpp.llama_types",
                  "llama_cpp._ggml", "llama_cpp._logger"],
    "vosk": ["vosk"],
    # Imported inside functions in `stc/research/browser.py`, so it is named
    # here for the same reason the other two are. Only the async API is used;
    # `playwright.sync_api` cannot drive concurrent page loads from one thread.
    "playwright": ["playwright", "playwright.async_api", "playwright._impl",
                   "pyee", "greenlet"],
    "sounddevice": ["sounddevice", "_sounddevice", "cffi", "_cffi_backend"],
    "pyttsx3": ["pyttsx3", "pyttsx3.drivers", "pyttsx3.drivers.sapi5",
                "comtypes", "comtypes.client", "comtypes.stream"],
}

optional_binaries = []
for package, modules in OPTIONAL_MODULES.items():
    try:
        __import__(package)
    except Exception:
        print(f"[stc.spec] {package} not installed; building without it")
        continue
    hiddenimports += modules
    try:
        optional_binaries += collect_dynamic_libs(package)
    except Exception as exc:  # noqa: BLE001 — no native libraries is fine
        print(f"[stc.spec] no dynamic libs for {package} ({exc})")

# Playwright's driver is a directory of JavaScript and a Node executable, none
# of which module collection can see. Without it the package imports cleanly in
# a frozen build and then fails on the first search -- which is exactly the
# failure `HeadlessBrowser.available()` is written to detect, and exactly the
# one nobody wants to ship.
try:
    import playwright  # noqa: F401

    datas += collect_data_files("playwright", include_py_files=False)
except Exception:
    print("[stc.spec] playwright not installed; building without the search browser")

# sounddevice does not import PortAudio — it loads the DLL by path out of a
# separate `_sounddevice_data` directory, which no amount of module collection
# will find. Without it a packaged build enumerates zero microphones and voice
# fails at the point of capture, long after the Vosk model looked fine.
try:
    import sounddevice  # noqa: F401

    datas += collect_data_files("_sounddevice_data")
except Exception:
    print("[stc.spec] sounddevice not installed; no PortAudio to bundle")

# Anything on this list appearing in a bundle is a build failure, not a size
# problem. Some of it is merely enormous; `django`, `fastapi` and friends are
# forbidden outright by the architecture, and shipping them would make the
# banned-technology rule a fiction. They arrive transitively — nothing in STC
# imports them — so the guard below checks the built tables rather than trusting
# this list to be complete.
BANNED_PACKAGES = (
    "torch", "torchvision", "torchaudio", "cv2", "transformers", "tokenizers",
    "huggingface_hub", "hf_xet", "safetensors", "sentencepiece",
    "django", "flask", "fastapi", "starlette", "uvicorn", "sse_starlette",
    "selenium", "av", "matplotlib", "pandas", "scipy", "sklearn",
    "openai", "anthropic", "cohere", "google",
)

excludes = list(BANNED_PACKAGES) + [
    # Qt modules STC does not use.
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebSockets", "PySide6.QtWebChannel",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic", "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtPositioning",
    "PySide6.QtSerialPort", "PySide6.QtSerialBus", "PySide6.QtSql",
    "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtUiTools",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtSpatialAudio",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtSensors",
    "PySide6.QtStateMachine", "PySide6.QtTextToSpeech",
    # Scientific stack pulled in by accident on some machines. `numpy` is
    # deliberately absent from this list when llama.cpp is bundled: it is a
    # hard import of `llama_cpp.llama`, so excluding it produces a build whose
    # AI runtime cannot import at all.
    "scipy", "matplotlib", "pandas", "PIL", "tkinter",
]

if "llama_cpp" in OPTIONAL_MODULES and "llama_cpp" in hiddenimports:
    hiddenimports.append("numpy")
else:
    excludes.append("numpy")

analysis = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=optional_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

# --- prune the Qt payload -----------------------------------------------------
#
# The `excludes` above only stop *Python* modules being imported. PySide6's
# PyInstaller hook separately collects Qt's own DLLs, QML plugins and
# translations, and it collects nearly all of them. Left alone that ships a
# 196 MB `Qt6WebEngineCore.dll` — a complete Chromium — inside an application
# whose defining constraint is that it is not a web app.
#
# Matching is on path fragments rather than module names because that is what
# the collected entries are: `PySide6/Qt6WebEngineCore.dll`,
# `PySide6/qml/QtWebEngine/...`, `PySide6/translations/qtwebengine_*.qm`.
#
# `opengl32sw.dll` is deliberately **kept**: it is the software OpenGL fallback,
# and the baseline machine is an Intel HD 520 whose older drivers are exactly
# the case it exists for.

UNWANTED_FRAGMENTS = (
    "webengine", "webview", "websockets", "webchannel",
    "quick3d", "qt6pdf", "qml/qtpdf", "texttospeech", "spatialaudio",
    "charts", "datavisualization", "qt6graphs", "multimedia",
    "bluetooth", "qt6nfc", "positioning", "serialport", "serialbus",
    "qt6sensors", "remoteobjects", "scxml", "qt6designer", "qt6help",
    "qt6sql", "qml/qttest", "qt6quicktest", "translations/",
    "3dcore", "3drender", "3danimation", "3dextras", "3dinput", "3dlogic",
)


def _wanted(entry) -> bool:
    name = str(entry[0]).replace("\\", "/").lower()
    # Scoped to Qt deliberately. An unscoped substring match would one day eat
    # something it was never aimed at — `libvosk.dll` and the ggml libraries
    # live in this same table.
    if not (name.startswith("pyside6/") or "/pyside6/" in name or name.startswith("qt6")):
        return True
    return not any(fragment in name for fragment in UNWANTED_FRAGMENTS)


analysis.binaries = [entry for entry in analysis.binaries if _wanted(entry)]
analysis.datas = [entry for entry in analysis.datas if _wanted(entry)]


# --- refuse to ship a bundle containing banned packages -----------------------
#
# `excludes` is a request, not a guarantee: a package can still arrive as a data
# file, a namespace package, or through a hook that runs after the exclude list
# is consulted. This checks the finished tables and stops the build, because a
# 999 MB bundle carrying torch and django is not something to discover later.

def _offenders(tables) -> dict:
    found: dict[str, int] = {}
    for table in tables:
        for entry in table:
            parts = str(entry[0]).replace("\\", "/").lower().split("/")
            for banned in BANNED_PACKAGES:
                if banned in parts or parts[0] == f"{banned}.libs":
                    found[banned] = found.get(banned, 0) + 1
    return found


offenders = _offenders((analysis.binaries, analysis.datas, analysis.pure))
if offenders:
    listed = ", ".join(f"{name} ({count} files)" for name, count in sorted(offenders.items()))
    raise SystemExit(
        f"[stc.spec] refusing to build: banned packages reached the bundle -> {listed}.\n"
        "            Something imported them transitively; find it rather than "
        "widening the exclude list."
    )

pyz = PYZ(analysis.pure)

executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="SmartTitanControls",
    debug=False,
    strip=False,
    upx=False,          # UPX-compressed Qt DLLs are a common source of AV false positives
    console=False,      # a GUI application: no console window
    icon=str(ROOT / "assets" / "icons" / "stc.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)

COLLECT(
    executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)
