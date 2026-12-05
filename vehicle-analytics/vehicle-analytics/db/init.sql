-- Schema for vehicle line-crossing events. Runs automatically on first Postgres start (docker-compose).
CREATE TABLE IF NOT EXISTS vehicle_events (
    id            BIGSERIAL PRIMARY KEY,
    session_id    TEXT        NOT NULL,                 -- one per pipeline run (tracker IDs restart each run)
    vehicle_id    BIGINT      NOT NULL,                 -- NvDCF tracker object id
    vehicle_type  TEXT,                                 -- detector label (car, ...)
    color         TEXT        NOT NULL DEFAULT 'unknown',
    direction     TEXT        NOT NULL CHECK (direction IN ('in', 'out')),
    confidence    REAL,                                 -- detector confidence at crossing time
    frame_number  BIGINT,
    stream_id     TEXT,
    ts            TIMESTAMPTZ NOT NULL DEFAULT now()    -- wall-clock UTC time of the crossing
);

CREATE INDEX IF NOT EXISTS idx_vehicle_events_ts    ON vehicle_events (ts DESC);
CREATE INDEX IF NOT EXISTS idx_vehicle_events_color ON vehicle_events (color);
-- A vehicle is counted once per session:
CREATE UNIQUE INDEX IF NOT EXISTS uq_vehicle_per_session ON vehicle_events (session_id, vehicle_id);
