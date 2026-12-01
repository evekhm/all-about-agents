-- Episode 02 Chaos Lab coordination schema (matches Table 5: Cloud SQL / PostgreSQL)

CREATE SEQUENCE IF NOT EXISTS fencing_seq START 1;

CREATE TABLE IF NOT EXISTS incidents (
    incident_key      TEXT PRIMARY KEY,
    repo              TEXT NOT NULL,
    failure_fingerprint TEXT NOT NULL,
    commit_sha        TEXT NOT NULL,
    state             TEXT NOT NULL CHECK (
        state IN ('IN_PROGRESS', 'PARKED', 'COMPLETED', 'SKIPPED', 'ESCALATED')
    ),
    lease_owner       TEXT,
    lease_expires_at  TIMESTAMPTZ,
    fencing_token     BIGINT NOT NULL DEFAULT 0,
    attempts          INT NOT NULL DEFAULT 0,
    idempotency_key   TEXT,
    pr_url            TEXT,
    trace_id          TEXT,
    event_json        JSONB,
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS control (
    scope              TEXT PRIMARY KEY, -- 'global' or 'repo:<name>'
    kill_switch        BOOLEAN NOT NULL DEFAULT FALSE,
    storm_paused_until TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS failures_window (
    id      BIGSERIAL PRIMARY KEY,
    repo    TEXT NOT NULL,
    ts      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_failures_window_ts ON failures_window (ts DESC);
CREATE INDEX IF NOT EXISTS idx_incidents_state ON incidents (state);
