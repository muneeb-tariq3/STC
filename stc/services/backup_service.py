"""Backup, restore, import and export.

Two distinct operations, deliberately not conflated:

* **Backup / restore** copies the SQLite file itself. It is exact, includes
  everything, and is the right tool for "put my machine back how it was".
  Restore is performed via the SQLite backup API so it works with WAL and does
  not depend on the file being closed.
* **Export / import** reads and writes a documented JSON document. It is
  portable, human-inspectable, and survives schema changes because it is keyed
  by field name rather than column order.

Import is **additive and non-destructive**. It never deletes existing rows and
never overwrites by id, because a merge that silently clobbers a user's data is
far worse than one that leaves a duplicate behind.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from stc.core.errors import StcError, ValidationError
from stc.core.logging_setup import get_logger
from stc.core.paths import AppPaths
from stc.db.connection import Database
from stc.models.activity import ActivityCategory
from stc.services.activity_service import ActivityService

_log = get_logger("services.backup")

EXPORT_FORMAT_VERSION = 1

# Tables carried by export/import, in dependency order so a restore can insert
# parents before children.
_EXPORTED_TABLES = ("projects", "tasks", "events", "resources", "notes", "settings")

MAX_BACKUPS = 10


class BackupService:
    def __init__(
        self, database: Database, paths: AppPaths, activity: ActivityService
    ) -> None:
        self._db = database
        self._paths = paths
        self._activity = activity

    # --- backup / restore ----------------------------------------------------

    def create_backup(self, label: str = "manual") -> Path:
        """Snapshot the database into the backups directory."""
        self._db.checkpoint()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self._paths.backups_dir / f"{label}-{stamp}.db"

        try:
            destination = sqlite3.connect(target)
            with destination:
                self._db.connection().backup(destination)
            destination.close()
        except (sqlite3.Error, OSError) as exc:
            raise StcError(
                "The backup couldn't be written.", detail=f"{target}: {exc}"
            ) from exc

        _log.info("Backup written: %s", target)
        self._activity.record(
            ActivityCategory.SYSTEM, "backup_created", f"Backup created ({label})",
            metadata={"path": str(target)},
        )
        self._prune_backups()
        return target

    def list_backups(self) -> list[dict[str, Any]]:
        entries = []
        for path in sorted(self._paths.backups_dir.glob("*.db"), reverse=True):
            stat = path.stat()
            entries.append({
                "name": path.name,
                "path": str(path),
                "sizeBytes": stat.st_size,
                "createdAt": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
            })
        return entries

    def restore_backup(self, backup_path: Path) -> None:
        """Replace the live database with a backup.

        A safety copy of the *current* state is taken first, so an accidental
        restore is itself recoverable.
        """
        source = Path(backup_path)
        if not source.exists():
            raise ValidationError("That backup file no longer exists.")

        try:
            probe = sqlite3.connect(source)
            ok = probe.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            probe.close()
        except sqlite3.Error as exc:
            raise ValidationError("That file isn't a Titan Controls backup.") from exc
        if not ok:
            raise ValidationError("That backup is damaged and can't be restored.")

        self.create_backup(label="pre-restore")

        try:
            with sqlite3.connect(source) as origin:
                origin.backup(self._db.connection())
        except sqlite3.Error as exc:
            raise StcError(
                "The restore failed; your existing data is unchanged.",
                detail=f"{source}: {exc}",
            ) from exc

        _log.info("Restored database from %s", source)
        self._activity.record(
            ActivityCategory.SYSTEM, "backup_restored", f"Restored from {source.name}",
            metadata={"path": str(source)},
        )

    def _prune_backups(self) -> None:
        backups = sorted(self._paths.backups_dir.glob("*.db"), key=lambda p: p.stat().st_mtime)
        for stale in backups[:-MAX_BACKUPS]:
            try:
                stale.unlink()
                _log.debug("Pruned old backup %s", stale.name)
            except OSError:
                _log.warning("Could not remove old backup %s", stale.name)

    # --- export / import -----------------------------------------------------

    def export_json(self, target: Path | None = None) -> Path:
        """Write a portable JSON document of the user's data."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        destination = (
            Path(target) if target
            else self._paths.exports_dir / f"stc-export-{stamp}.json"
        )

        document: dict[str, Any] = {
            "format": "smart-titan-controls-export",
            "formatVersion": EXPORT_FORMAT_VERSION,
            "exportedAt": datetime.now().isoformat(timespec="seconds"),
            "tables": {},
        }

        with self._db.read() as conn:
            for table in _EXPORTED_TABLES:
                rows = conn.execute(f"SELECT * FROM {table}").fetchall()
                document["tables"][table] = [dict(row) for row in rows]

        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(json.dumps(document, indent=2), encoding="utf-8")
        except OSError as exc:
            raise StcError("The export couldn't be written.", detail=str(exc)) from exc

        counts = {t: len(r) for t, r in document["tables"].items()}
        _log.info("Exported %s to %s", counts, destination)
        self._activity.record(
            ActivityCategory.SYSTEM, "data_exported", "Exported data",
            metadata={"path": str(destination), "counts": counts},
        )
        return destination

    def import_json(self, source: Path) -> dict[str, int]:
        """Merge a previously exported document into the database.

        Rows are inserted without their original ids so nothing existing is
        overwritten. Returns per-table counts of rows added.
        """
        path = Path(source)
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValidationError("That file isn't a valid Titan Controls export.") from exc

        if document.get("format") != "smart-titan-controls-export":
            raise ValidationError("That file isn't a Titan Controls export.")
        version = int(document.get("formatVersion", 0))
        if version > EXPORT_FORMAT_VERSION:
            raise ValidationError(
                "That export was made by a newer version of Titan Controls."
            )

        tables = document.get("tables", {})
        added: dict[str, int] = {}

        # Imported rows get fresh ids, so every foreign key in the document
        # must be rewritten to point at the new ids. Without this remap a task
        # would keep its old project_id and fail the foreign-key check (or,
        # worse, attach itself to an unrelated existing project).
        remap: dict[str, dict[int, int]] = {table: {} for table in _EXPORTED_TABLES}
        foreign_keys = {
            "tasks": {"project_id": "projects"},
            "events": {"project_id": "projects", "task_id": "tasks"},
            "resources": {"project_id": "projects"},
            "notes": {"project_id": "projects", "task_id": "tasks"},
        }

        with self._db.transaction() as conn:
            for table in _EXPORTED_TABLES:
                rows = tables.get(table) or []
                if not rows:
                    continue
                columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
                references = foreign_keys.get(table, {})
                count = 0

                for row in rows:
                    original_id = row.get("id")
                    # Drop ids so SQLite assigns fresh ones; drop unknown keys
                    # so an export from a newer schema still imports cleanly.
                    payload = {k: v for k, v in row.items() if k in columns and k != "id"}
                    if not payload:
                        continue

                    for column, parent in references.items():
                        old = payload.get(column)
                        # An unresolvable reference becomes NULL rather than
                        # blocking the whole import.
                        payload[column] = remap[parent].get(old) if old is not None else None

                    names = ", ".join(payload)
                    placeholders = ", ".join("?" for _ in payload)
                    verb = "INSERT OR REPLACE" if table == "settings" else "INSERT OR IGNORE"
                    cursor = conn.execute(
                        f"{verb} INTO {table} ({names}) VALUES ({placeholders})",
                        list(payload.values()),
                    )
                    if cursor.rowcount and original_id is not None:
                        remap[table][original_id] = int(cursor.lastrowid)
                    count += cursor.rowcount or 0

                added[table] = count

        _log.info("Imported %s from %s", added, path)
        self._activity.record(
            ActivityCategory.SYSTEM, "data_imported", "Imported data",
            metadata={"path": str(path), "counts": added},
        )
        return added
