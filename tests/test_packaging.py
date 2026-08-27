"""Packaging correctness.

A packaged build fails in ways a source run never does: content resolved from
the wrong directory, a data file nobody remembered to bundle, a spec that has
drifted from the tree it packages. These are cheap to check and expensive to
discover from an installer.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"


# --- path resolution under a frozen build ------------------------------------

def test_frozen_install_root_follows_the_pyinstaller_bundle(monkeypatch, tmp_path):
    """Bundled content lives in `_MEIPASS`, not beside the executable.

    Getting this wrong produces a build that starts and then cannot find its
    own QML — the classic "works from source, broken when packaged" failure.
    """
    from stc.core import paths as paths_module

    bundle = tmp_path / "_internal"
    bundle.mkdir()

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "SmartTitanControls.exe"))

    assert paths_module.install_root() == bundle.resolve()


def test_frozen_build_without_meipass_falls_back_to_the_executable(monkeypatch, tmp_path):
    from stc.core import paths as paths_module

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "SmartTitanControls.exe"))

    assert paths_module.install_root() == tmp_path.resolve()


def test_development_install_root_is_the_repository(monkeypatch):
    from stc.core import paths as paths_module

    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert paths_module.install_root() == ROOT


def test_frozen_data_root_is_the_user_profile(monkeypatch, tmp_path):
    """Program Files is not writable; the database must not be put there."""
    from stc.core import paths as paths_module

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("STC_DEV_DATA", raising=False)

    root = paths_module._default_data_root()
    assert root == tmp_path / "SmartTitanControls"


# --- the spec matches the tree it packages -----------------------------------

@pytest.fixture(scope="module")
def spec_text() -> str:
    return (PACKAGING / "stc.spec").read_text(encoding="utf-8")


def test_packaging_files_exist():
    for name in ("stc.spec", "build.ps1", "installer.iss", "version_info.txt", "README.md"):
        assert (PACKAGING / name).is_file(), f"packaging/{name} is missing"


def test_the_icon_the_spec_references_exists():
    assert (ROOT / "assets" / "icons" / "stc.ico").is_file()


def test_spec_bundles_everything_read_at_runtime(spec_text):
    """QML, fonts and migrations are read from disk, so they must be data files."""
    for required in ("ui", "assets", "migrations"):
        assert required in spec_text, f"the spec does not bundle {required}"


def test_spec_bundles_the_optional_runtimes(spec_text):
    """The runtimes ship; the model weights do not.

    Someone who ran an installer cannot `pip install` an extra, so leaving
    llama.cpp and Vosk out would make AI and voice permanently unreachable in
    the shipped product. They are small (9 MB and 52 MB). The weights are not
    (2.4 GB), and live in the user's data directory instead.
    """
    assert "llama_cpp" in spec_text and "vosk" in spec_text
    assert "collect_dynamic_libs" in spec_text, "native libraries would be missing"
    assert ".gguf" not in spec_text.replace("Qwen3-4B GGUF", ""), "weights must not be bundled"


def test_spec_never_collects_whole_optional_packages(spec_text):
    """`collect_submodules` on llama_cpp or vosk is how torch got in.

    `llama_cpp.server` pulls fastapi and its world; `vosk.transcriber` pulls av.
    Once, that produced a 999 MB bundle containing torch, OpenCV, transformers,
    django and selenium.
    """
    for package in ("llama_cpp", "vosk"):
        assert f'collect_submodules("{package}")' not in spec_text
        assert f"collect_submodules('{package}')" not in spec_text


def test_spec_refuses_banned_packages(spec_text):
    """The build must fail rather than quietly ship forbidden technology."""
    assert "BANNED_PACKAGES" in spec_text
    for banned in ("torch", "django", "fastapi", "selenium", "transformers", "openai"):
        assert f'"{banned}"' in spec_text, f"{banned} is not guarded against"
    assert "refusing to build" in spec_text, "the guard does not stop the build"


def test_spec_keeps_numpy_when_llama_is_bundled(spec_text):
    """numpy is a hard import of llama_cpp.llama.

    Excluding it produces a build that looks fine and whose AI runtime cannot
    import at all.
    """
    assert 'hiddenimports.append("numpy")' in spec_text


# --- the built bundle, when one exists ---------------------------------------

BUNDLE = ROOT / "dist" / "Smart Titan Controls"
needs_bundle = pytest.mark.skipif(
    not BUNDLE.is_dir(), reason="no build in dist/; run packaging/build.ps1 first"
)


@needs_bundle
def test_built_bundle_contains_no_banned_package():
    banned = ("torch", "cv2", "transformers", "django", "selenium", "fastapi", "av")
    present = sorted(
        name for name in banned
        if (BUNDLE / "_internal" / name).exists()
    )
    assert not present, f"banned packages shipped in the bundle: {present}"


@needs_bundle
def test_built_bundle_ships_the_runtimes_but_not_the_weights():
    internal = BUNDLE / "_internal"
    assert (internal / "llama_cpp" / "lib").is_dir(), "llama.cpp runtime missing"
    assert (internal / "vosk").is_dir(), "vosk runtime missing"

    weights = list(BUNDLE.rglob("*.gguf")) + list(BUNDLE.rglob("vosk-model*"))
    assert not weights, f"model weights must not be bundled: {weights[:3]}"


@needs_bundle
def test_built_bundle_ships_the_search_browser_driver_but_not_chromium():
    """The same split as the models: the runtime ships, the payload does not.

    Playwright without `driver/package` imports cleanly and fails on the first
    search, which is the one failure mode worth a test of its own. Chromium
    itself stays out -- 150 MB downloaded once into the user's profile, exactly
    like the model weights.
    """
    internal = BUNDLE / "_internal"
    assert (internal / "playwright" / "driver" / "package").is_dir(), (
        "the playwright driver is missing; search would fail at first use"
    )
    browsers = [
        path for path in BUNDLE.rglob("chrome.exe")
    ] + [path for path in BUNDLE.rglob("headless_shell.exe")]
    assert not browsers, f"Chromium must not be bundled: {browsers[:2]}"


@needs_bundle
def test_built_bundle_stays_within_a_sane_size():
    """A regression here means something transitive crept back in."""
    total_mb = sum(f.stat().st_size for f in BUNDLE.rglob("*") if f.is_file()) / (1024 * 1024)
    # 400 MB: ~275 MB of application, Qt and the two model runtimes, plus the
    # ~101 MB playwright package and its Node driver. Every one of those is a
    # deliberate line in the spec, so anything above this arrived on its own.
    assert total_mb < 400, f"bundle is {total_mb:.0f} MB; something unexpected is in it"


def test_installer_targets_the_real_data_directory():
    """The uninstaller offers to delete the data directory; it must name the
    one `paths.py` actually uses."""
    from stc import __app_id__

    installer = (PACKAGING / "installer.iss").read_text(encoding="utf-8")
    assert f"{{localappdata}}\\{__app_id__}" in installer


def test_version_metadata_agrees_across_the_build():
    """A version bump missed in one file produces an installer that disagrees
    with the application it installs."""
    from stc import __version__

    version_info = (PACKAGING / "version_info.txt").read_text(encoding="utf-8")
    installer = (PACKAGING / "installer.iss").read_text(encoding="utf-8")

    major, minor, patch = __version__.split(".")
    # The Windows resource carries the four-part form: 0.1.0 -> 0.1.0.0.
    assert f"({major}, {minor}, {patch}, 0)" in version_info
    assert f'"{__version__}.0"' in version_info
    assert re.search(rf'AppVersion\s+"{re.escape(__version__)}"', installer)
