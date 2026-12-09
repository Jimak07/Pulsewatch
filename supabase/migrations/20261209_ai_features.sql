-- PulseWatch AI Features Migration (Supabase / PostgreSQL)
-- Idempotent migration adding:
--   1. Anomaly detection telemetry columns on "HealthChecks"
--   2. Per-monitor anomaly alert toggle on "Server"
--   3. Confirmed downtime incidents table with NVIDIA NIM AI triage fields

BEGIN;

-- 1. HealthChecks anomaly detection columns
ALTER TABLE "HealthChecks"
    ADD COLUMN IF NOT EXISTS is_anomaly BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE "HealthChecks"
    ADD COLUMN IF NOT EXISTS anomaly_score DOUBLE PRECISION NULL;

CREATE INDEX IF NOT EXISTS ix_healthchecks_server_timestamp
    ON "HealthChecks" (server_id, timestamp);

-- 2. Monitors ("Server") per-monitor anomaly alert toggle
ALTER TABLE "Server"
    ADD COLUMN IF NOT EXISTS anomaly_alerts_enabled BOOLEAN NOT NULL DEFAULT TRUE;

-- 3. Confirmed downtime incidents table + AI triage fields
CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    server_id INTEGER NOT NULL REFERENCES "Server" (server_id) ON DELETE CASCADE,
    user_id INTEGER NULL REFERENCES users (id),
    hostname VARCHAR NOT NULL,
    target_address VARCHAR NOT NULL,
    status VARCHAR NOT NULL DEFAULT 'DOWN',
    status_code INTEGER NULL,
    reason TEXT NULL,
    started_at VARCHAR NOT NULL,
    resolved_at VARCHAR NULL,
    ai_summary TEXT NULL,
    ai_suggested_action TEXT NULL
);

ALTER TABLE incidents
    ADD COLUMN IF NOT EXISTS ai_summary TEXT NULL;

ALTER TABLE incidents
    ADD COLUMN IF NOT EXISTS ai_suggested_action TEXT NULL;

CREATE INDEX IF NOT EXISTS ix_incidents_server_id
    ON incidents (server_id);

CREATE INDEX IF NOT EXISTS ix_incidents_user_id
    ON incidents (user_id);

CREATE INDEX IF NOT EXISTS ix_incidents_started_at
    ON incidents (started_at DESC);

COMMIT;
