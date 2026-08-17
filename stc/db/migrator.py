"""Forward-only schema migrations.

Every schema change ships as a new numbered ``.sql`` file in ``migrations/``.
Files are applied in numeric order inside a single transaction each, and the
applied version is recorded in ``schema_migrations``. Files are never edited
after release — a mistake is corrected by adding the next migration.

There is no "down" migration. Rolling back a desktop database in place is more
dangerous than restoring the automatic pre-migration backup, which is what
:meth:`Migrator.migrate` takes before it touches an existing database.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from stc.core.errors import MigrationError
from stc.core.logging_setup import get_logger
from stc.db.connection import Database

_log = get_logger("db.migrator")

_FILENAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    path: Path

    def read(self) -> str:
        return self.path.read_text(encoding="utf-8")

    def statements(self) -> list[str]:
        """Split the file into individual statements.

        ``executescript`` cannot be used here: it implicitly commits, which
        would break the surrounding transaction and could leave a migration
        half-applied. ``sqlite3.complete_statement`` gives a correct split that
        respects semicolons inside string literals and ``BEGIN ... END`` blocks.
        """
        statements: list[str] = []
        buffer = ""
        for line in self.read().splitlines(keepends=True):
            if not buffer and not line.strip():
                continue
            buffer += line
            if sqlite3.complete_statement(buffer):
                statement = buffer.strip()
                if statement:
                    statements.append(statement)
                buffer = ""

        leftover = buffer.strip()
        if leftover and not leftover.startswith("--"):
            raise MigrationError(
                "The application's database files are damaged.",
                detail=f"{self.path.name}: incomplete trailing SQL statement",
            )
        return statements


class Migrator:
    def __init__(self, database: Database, migrations_dir: Path | None = None) -> None:
        self._db = database
        self._dir = migrations_dir or MIGRATIONS_DIR

    def discover(self) -> list[Migration]:
        """All migration files on disk, ordered by version."""
        found: list[Migration] = []
        for path in sorted(self._dir.glob("*.sql")):
            match = _FILENAME.match(path.name)
            if not match:
                raise MigrationError(
                    "The application's database files are damaged.",
                    detail=f"unexpected migration filename: {path.name}",
                )
            found.append(Migration(int(match.group(1)), match.group(2), path))

        versions = [m.version for m in found]
        if len(set(versions)) != len(versions):
            raise MigrationError(
                "The application's database files are damaged.",
                detail=f"duplicate migration versions: {versions}",
            )
        return found

    def current_version(self) -> int:
        conn = self._db.connection()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version     INTEGER PRIMARY KEY,
                name        TEXT    NOT NULL,
                applied_at  TEXT    NOT NULL
            )
            """
        )
        row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
        return int(row["v"]) if row and row["v"] is not None else 0

    def pending(self) -> list[Migration]:
        current = self.current_version()
        return [m for m in self.discover() if m.version > current]

    def migrate(self) -> int:
        """Apply every pending migration. Returns the number applied."""
        pending = self.pending()
        if not pending:
            _log.debug("Database schema is up to date (v%d)", self.current_version())
            return 0

        if self.current_version() > 0:
            self._backup_before_migration()

        applied = 0
        for migration in pending:
            _log.info("Applying migration %04d_%s", migration.version, migration.name)
            try:
                with self._db.transaction() as conn:
                    for statement in migration.statements():
                        conn.execute(statement)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, applied_at) "
                        "VALUES (?, ?, ?)",
                        (
                            migration.version,
                            migration.name,
                            datetime.now().isoformat(timespec="seconds"),
                        ),
                    )
            except sqlite3.Error as exc:
                raise MigrationError(
                    "Your database could not be upgraded, so no changes were made.",
                    detail=f"{migration.path.name}: {exc}",
                ) from exc
            applied += 1

        _log.info("Database migrated to v%d (%d applied)", self.current_version(), applied)
        return applied

    def _backup_before_migration(self) -> None:
        """Copy the database aside so a failed upgrade is always recoverable."""
        source = self._db.path
        if not source.exists():
            return
        self._db.checkpoint()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = source.parent.parent / "backups" / f"pre-migration-{stamp}.db"
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(source, target)
            _log.info("Pre-migration backup written to %s", target)
        except OSError as exc:
            _log.warning("Could not write pre-migration backup: %s", exc)
