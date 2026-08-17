-- STC initial schema (v1)
--
-- Conventions used throughout:
--   * Primary keys are INTEGER PRIMARY KEY (rowid aliases) — fast and compact.
--   * Timestamps are ISO-8601 TEXT in local time ('YYYY-MM-DD HH:MM:SS').
--     SQLite has no date type; text sorts correctly and stays human-readable
--     in backups and exports.
--   * Dates without a time (due dates) are stored as 'YYYY-MM-DD'.
--   * Enum-like columns are constrained with CHECK so bad data cannot land
--     even if a future repository forgets to validate.
--   * created_at / updated_at are written by the repository layer, not by
--     triggers, so all logic stays inspectable in Python.

-- ---------------------------------------------------------------------------
-- settings — user preferences, one row per key
-- ---------------------------------------------------------------------------
CREATE TABLE settings (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    value_type  TEXT NOT NULL DEFAULT 'string'
                CHECK (value_type IN ('string', 'int', 'float', 'bool', 'json')),
    updated_at  TEXT NOT NULL
);

-- ---------------------------------------------------------------------------
-- projects — top-level containers for work
-- ---------------------------------------------------------------------------
CREATE TABLE projects (
    id           INTEGER PRIMARY KEY,
    name         TEXT    NOT NULL,
    description  TEXT    NOT NULL DEFAULT '',
    status       TEXT    NOT NULL DEFAULT 'active'
                 CHECK (status IN ('active', 'on_hold', 'completed', 'archived')),
    color        TEXT    NOT NULL DEFAULT '',
    icon         TEXT    NOT NULL DEFAULT '',
    progress     INTEGER NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
    starts_on    TEXT,
    due_on       TEXT,
    created_at   TEXT    NOT NULL,
    updated_at   TEXT    NOT NULL,
    archived_at  TEXT
);

CREATE INDEX idx_projects_status ON projects (status);
CREATE UNIQUE INDEX idx_projects_name ON projects (name COLLATE NOCASE);

-- ---------------------------------------------------------------------------
-- tasks — the primary unit of work
-- ---------------------------------------------------------------------------
CREATE TABLE tasks (
    id            INTEGER PRIMARY KEY,
    project_id    INTEGER REFERENCES projects (id) ON DELETE SET NULL,
    title         TEXT    NOT NULL,
    notes         TEXT    NOT NULL DEFAULT '',
    status        TEXT    NOT NULL DEFAULT 'todo'
                  CHECK (status IN ('todo', 'in_progress', 'blocked', 'done', 'cancelled')),
    priority      TEXT    NOT NULL DEFAULT 'normal'
                  CHECK (priority IN ('low', 'normal', 'high', 'urgent')),
    due_on        TEXT,
    due_time      TEXT,
    completed_at  TEXT,
    sort_order    INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL
);

CREATE INDEX idx_tasks_project ON tasks (project_id);
CREATE INDEX idx_tasks_status ON tasks (status);
CREATE INDEX idx_tasks_due ON tasks (due_on);

-- ---------------------------------------------------------------------------
-- events — calendar entries and scheduled task occurrences
--
-- A row either stands alone (a meeting) or points at a task via task_id
-- (a scheduled block of work). One table keeps the calendar query trivial.
-- ---------------------------------------------------------------------------
CREATE TABLE events (
    id           INTEGER PRIMARY KEY,
    task_id      INTEGER REFERENCES tasks (id) ON DELETE CASCADE,
    project_id   INTEGER REFERENCES projects (id) ON DELETE SET NULL,
    title        TEXT    NOT NULL,
    description  TEXT    NOT NULL DEFAULT '',
    kind         TEXT    NOT NULL DEFAULT 'event'
                 CHECK (kind IN ('event', 'task_block', 'reminder')),
    starts_at    TEXT    NOT NULL,
    ends_at      TEXT,
    all_day      INTEGER NOT NULL DEFAULT 0 CHECK (all_day IN (0, 1)),
    recurrence   TEXT    NOT NULL DEFAULT '',
    reminder_at  TEXT,
    created_at   TEXT    NOT NULL,
    updated_at   TEXT    NOT NULL
);

CREATE INDEX idx_events_starts ON events (starts_at);
CREATE INDEX idx_events_task ON events (task_id);

-- ---------------------------------------------------------------------------
-- resources — user-registered targets STC can act on
--
-- This is what turns "open the design folder" into a real path. Rows are the
-- only things OPEN_FILE / OPEN_FOLDER / OPEN_APPLICATION may resolve to by
-- name, alongside the scanned Windows application index.
-- ---------------------------------------------------------------------------
CREATE TABLE resources (
    id           INTEGER PRIMARY KEY,
    project_id   INTEGER REFERENCES projects (id) ON DELETE CASCADE,
    name         TEXT    NOT NULL,
    kind         TEXT    NOT NULL
                 CHECK (kind IN ('file', 'folder', 'url', 'application', 'note_link')),
    target       TEXT    NOT NULL,
    description  TEXT    NOT NULL DEFAULT '',
    pinned       INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1)),
    last_used_at TEXT,
    use_count    INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT    NOT NULL,
    updated_at   TEXT    NOT NULL
);

CREATE INDEX idx_resources_kind ON resources (kind);
CREATE INDEX idx_resources_name ON resources (name COLLATE NOCASE);

-- ---------------------------------------------------------------------------
-- notes — free-form text, optionally attached to a project or task
-- ---------------------------------------------------------------------------
CREATE TABLE notes (
    id          INTEGER PRIMARY KEY,
    project_id  INTEGER REFERENCES projects (id) ON DELETE CASCADE,
    task_id     INTEGER REFERENCES tasks (id) ON DELETE CASCADE,
    title       TEXT    NOT NULL DEFAULT '',
    body        TEXT    NOT NULL DEFAULT '',
    pinned      INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1)),
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE INDEX idx_notes_project ON notes (project_id);

-- ---------------------------------------------------------------------------
-- activity — append-only audit of what happened, for the Activity page
--
-- Never updated, never deleted except by retention pruning.
-- ---------------------------------------------------------------------------
CREATE TABLE activity (
    id           INTEGER PRIMARY KEY,
    occurred_at  TEXT    NOT NULL,
    category     TEXT    NOT NULL
                 CHECK (category IN ('task', 'project', 'schedule', 'note',
                                     'resource', 'system', 'command', 'voice')),
    action       TEXT    NOT NULL,
    summary      TEXT    NOT NULL,
    entity_type  TEXT    NOT NULL DEFAULT '',
    entity_id    INTEGER,
    metadata     TEXT    NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_activity_occurred ON activity (occurred_at DESC);
CREATE INDEX idx_activity_category ON activity (category);

-- ---------------------------------------------------------------------------
-- command_history — every pipeline run, successful or not
--
-- Feeds the "did you mean" behaviour, the deterministic resolver's learned
-- aliases, and diagnostics for rejected commands. `source` records whether the
-- intent came from the deterministic resolver or the local model, which is how
-- SLM accuracy is measured over time.
-- ---------------------------------------------------------------------------
CREATE TABLE command_history (
    id            INTEGER PRIMARY KEY,
    occurred_at   TEXT    NOT NULL,
    raw_input     TEXT    NOT NULL,
    normalized    TEXT    NOT NULL DEFAULT '',
    input_mode    TEXT    NOT NULL DEFAULT 'text'
                  CHECK (input_mode IN ('text', 'voice', 'ui')),
    intent        TEXT    NOT NULL DEFAULT '',
    entities      TEXT    NOT NULL DEFAULT '{}',
    source        TEXT    NOT NULL DEFAULT 'deterministic'
                  CHECK (source IN ('deterministic', 'model', 'ui')),
    status        TEXT    NOT NULL
                  CHECK (status IN ('ok', 'needs_input', 'rejected', 'failed')),
    error_code    TEXT    NOT NULL DEFAULT '',
    duration_ms   INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX idx_command_history_occurred ON command_history (occurred_at DESC);
CREATE INDEX idx_command_history_intent ON command_history (intent);
