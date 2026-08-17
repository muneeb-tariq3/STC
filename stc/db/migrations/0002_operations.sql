-- Operations log (v2)
--
-- An "operation" is a dated operational record: a cost, a receipt, a
-- milestone, an incident. It is what the supplied Operations Center design's
-- "Finance & Cashflow" table displays, generalised so it is useful without
-- inventing a finance product.
--
-- Money is stored as a SIGNED INTEGER in minor units (cents/paisa), never as
-- REAL. Binary floating point cannot represent 0.1, and a ledger that quietly
-- loses a cent per row is worse than one that stores no money at all.
-- Positive = inflow, negative = outflow, NULL = not a monetary entry.

CREATE TABLE operations (
    id            INTEGER PRIMARY KEY,
    project_id    INTEGER REFERENCES projects (id) ON DELETE SET NULL,
    title         TEXT    NOT NULL,
    category      TEXT    NOT NULL DEFAULT '',
    status        TEXT    NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('planned', 'pending', 'completed', 'cancelled')),
    amount_minor  INTEGER,
    currency      TEXT    NOT NULL DEFAULT '',
    occurred_on   TEXT    NOT NULL,
    notes         TEXT    NOT NULL DEFAULT '',
    created_at    TEXT    NOT NULL,
    updated_at    TEXT    NOT NULL
);

CREATE INDEX idx_operations_occurred ON operations (occurred_on DESC);
CREATE INDEX idx_operations_status ON operations (status);
CREATE INDEX idx_operations_category ON operations (category COLLATE NOCASE);
CREATE INDEX idx_operations_project ON operations (project_id);
