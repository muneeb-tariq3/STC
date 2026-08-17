# Database Architecture

SQLite is the only persistence layer. One file, one writer, no server, no ORM.

```
QML  →  Bridge  →  Service  →  Repository  →  SQLite
```

**Every SQL statement in STC lives in `stc/repositories/`.** Ad-hoc SQL
elsewhere is a defect, not a shortcut.

---

## 1. Connection

`stc/db/connection.py`.

| Pragma | Value | Why |
|---|---|---|
| `journal_mode` | `WAL` | Background readers proceed while the UI thread writes |
| `synchronous` | `NORMAL` | Correct with WAL; far cheaper than `FULL` |
| `busy_timeout` | 5000 ms | Absorbs brief contention instead of failing |
| `foreign_keys` | `ON` | The schema's `ON DELETE` rules are load-bearing |

Connections are **thread-local** — `sqlite3` forbids sharing across threads,
and STC deliberately runs work on background threads. Writes are serialised
process-wide by a lock, since SQLite allows one writer.

`isolation_level=None`: transactions are explicit (`BEGIN IMMEDIATE` …
`COMMIT`), never implicit.

**Shutdown**: a connection can only be closed by the thread that opened it. The
worker pool stops first, so those threads are gone and their connections are
released at process exit — safe, because the WAL is checkpointed first. The log
records how many were closed versus left.

---

## 2. Migrations

`stc/db/migrations/NNNN_name.sql`, applied in numeric order, each inside one
transaction, recorded in `schema_migrations`.

**Forward-only.** There is no down migration: rolling a desktop database back
in place is more dangerous than restoring the automatic pre-migration backup,
which `Migrator.migrate()` takes before touching an existing database.

Files are never edited after release; a mistake is corrected by adding the next
migration.

> **Implementation note.** `executescript()` is *not* used, despite being the
> obvious choice. It issues an implicit `COMMIT`, which ends the surrounding
> transaction and can leave a migration half-applied. Files are split with
> `sqlite3.complete_statement()` — which respects semicolons inside string
> literals and `BEGIN … END` blocks — and executed statement by statement
> inside our own transaction. This was verified empirically before being relied
> on.

---

## 3. Conventions

* Primary keys are `INTEGER PRIMARY KEY` (rowid aliases) — fast and compact.
* Timestamps are ISO-8601 **TEXT**, local time, `YYYY-MM-DD HH:MM:SS`. SQLite
  has no date type; text sorts correctly and stays readable in backups.
* Dates without a time are `YYYY-MM-DD`; times are `HH:MM`.
* Enum-like columns carry `CHECK` constraints, so bad data cannot land even if
  a future repository forgets to validate.
* Booleans are `INTEGER` 0/1 with a `CHECK`.
* `created_at` / `updated_at` are written by the repository layer, **not by
  triggers**, so all logic stays inspectable in Python.

---

## 4. Tables

| Table | Purpose | Notable |
|---|---|---|
| `schema_migrations` | Applied versions | Managed by `Migrator` |
| `settings` | Typed key/value preferences | `value_type` ∈ string/int/float/bool/json |
| `projects` | Work containers | Unique name (`COLLATE NOCASE`); `progress` is a cached aggregate |
| `tasks` | The primary unit of work | `project_id` → `ON DELETE SET NULL` |
| `events` | Calendar entries **and** scheduled task blocks | `task_id` → `ON DELETE CASCADE` |
| `resources` | Registered folders/files/URLs/apps | **A safety boundary** — see below |
| `notes` | Free text, optionally attached | Cascades from project and task |
| `activity` | Append-only audit trail | Pruned by retention |
| `command_history` | Every pipeline run | Records `source` = deterministic/model/ui |

### Deletion semantics, deliberately chosen

* Deleting a **project** sets its tasks' `project_id` to `NULL`. Losing a
  project must not silently destroy the work logged against it.
* Deleting a **task** cascades to its calendar blocks and notes — those have no
  meaning without it.

### `resources` is a security boundary

`OPEN_FILE` / `OPEN_FOLDER` / `OPEN_APPLICATION` may only resolve to a
registered resource or an entry in the scanned application index. A path
produced by the model resolves to nothing. There is deliberately **no
filesystem-search fallback**: guessing which "reports" folder was meant is how
the wrong thing gets opened.

### `command_history` measures the architecture

`accuracy_by_source()` tallies outcomes per resolution source. A rising `model`
share against `deterministic` means resolver patterns are missing — the
deterministic-first policy is measurable, not aspirational.

---

## 5. Repositories

`BaseRepository` provides the primitives; concrete repositories stay
declarative.

Column names are **never** interpolated from caller input — only from a
repository's own `columns` allow-list, which is what makes the generic helpers
injection-safe. `_filtered()` drops unknown keys rather than trusting them.

`LIKE` patterns go through `escape_like()` with `ESCAPE '\'`, so a user typing
`%` searches for a literal `%` instead of matching every row.

Timestamps are stamped only for tables that declare those columns — append-only
tables record `occurred_at` and have no `created_at`/`updated_at` at all.

---

## 6. Backup, restore, import, export

Two operations, deliberately not conflated (`BackupService`):

**Backup / restore** copies the database via the SQLite backup API — exact,
complete, WAL-safe, and the right tool for "put my machine back how it was".
Restore takes a safety copy of the current state first, so an accidental
restore is itself recoverable. Backups are capped at 10.

**Export / import** reads and writes a documented JSON document — portable,
inspectable, and keyed by field name so it survives schema changes.

Import is **additive and non-destructive**: it never deletes and never
overwrites by id. Rows get fresh ids, and **every foreign key is remapped** to
the new ids as they are assigned. Without that remap an imported task would
keep its old `project_id` and either fail the foreign-key check or — worse —
attach itself to an unrelated existing project. An unresolvable reference
becomes `NULL` rather than blocking the whole import.

---

## 7. Adding a table

1. Write the next `NNNN_*.sql` migration. Never edit an existing one.
2. Add a dataclass in `stc/models/` with `from_row()` and `to_dict()`.
3. Add a repository with `table` and `columns` declared.
4. Add a service that owns the rules.
5. Add it to `_EXPORTED_TABLES` and, if it has foreign keys, to the import
   remap table in `BackupService`.
