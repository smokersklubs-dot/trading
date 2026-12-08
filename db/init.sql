CREATE TABLE IF NOT EXISTS research_events (
 id BIGSERIAL PRIMARY KEY,
 kind TEXT NOT NULL CHECK (kind IN ('backtest')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 payload JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS research_events_created ON research_events(created_at DESC);
