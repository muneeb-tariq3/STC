"""Filesystem layout for STC.

Two distinct roots exist and must not be confused:

* **Install root** — read-only application content shipped with STC
  (Python packages, QML, bundled assets). Under a frozen build this lives
  inside the distribution directory.
* **Data root** — writable per-user state (SQLite database, logs, backups,
  exports, downloaded model weights). Never inside the install root for an
  installed build, because Program Files is not user-writable.

During development both roots resolve inside the repository so the project
stays self-contained and easy to wipe.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from stc import __app_id__

_DEV_MARKER = "STC_DEV_DATA"


def is_frozen() -> bool:
    """True when running from a PyInstaller-style bundle."""
    return getattr(sys, "frozen", False)


def install_root() -> Path:
    """Directory containing the application's read-only content.

    Under a frozen build this is **not** the directory holding the executable.
    PyInstaller unpacks bundled data to `sys._MEIPASS` — `_internal/` beside the
    binary in a one-directory build, a temporary directory in a one-file build.
    Resolving to the executable's own directory instead would leave a packaged
    STC unable to find its QML, its fonts or its migrations, while working
    perfectly from source.
    """
    if is_frozen():
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle:
            return Path(bundle).resolve()
        return Path(sys.executable).resolve().parent
    # stc/core/paths.py -> stc/core -> stc -> repository root
    return Path(__file__).resolve().parents[2]


def _default_data_root() -> Path:
    if is_frozen():
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return Path(base) / __app_id__
    # Development: keep everything beside the source tree.
    return install_root() / "data"


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Resolved, guaranteed-to-exist application directories."""

    install_root: Path
    data_root: Path
    qml_root: Path
    assets_root: Path
    config_dir: Path
    database_dir: Path
    logs_dir: Path
    models_dir: Path
    backups_dir: Path
    exports_dir: Path
    cache_dir: Path

    @property
    def database_file(self) -> Path:
        return self.database_dir / "stc.db"

    @property
    def user_config_file(self) -> Path:
        return self.config_dir / "settings.json"

    @property
    def model_manifest_file(self) -> Path:
        return self.models_dir / "manifest.json"

    def ensure(self) -> None:
        """Create every writable directory. Safe to call repeatedly."""
        for directory in (
            self.data_root,
            self.config_dir,
            self.database_dir,
            self.logs_dir,
            self.models_dir,
            self.backups_dir,
            self.exports_dir,
            self.cache_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def app_paths() -> AppPaths:
    """Resolve the application paths once per process.

    ``STC_DEV_DATA`` overrides the data root, which lets tests and throwaway
    profiles run against an isolated directory.
    """
    root = install_root()
    data_root = Path(os.environ.get(_DEV_MARKER, _default_data_root())).resolve()

    paths = AppPaths(
        install_root=root,
        data_root=data_root,
        qml_root=root / "ui",
        assets_root=root / "assets",
        config_dir=data_root / "config",
        database_dir=data_root / "database",
        logs_dir=data_root / "logs",
        models_dir=root / "models" if not is_frozen() else data_root / "models",
        backups_dir=data_root / "backups",
        exports_dir=data_root / "exports",
        cache_dir=data_root / "cache",
    )
    paths.ensure()
    return paths
