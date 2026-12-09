CREATE TABLE IF NOT EXISTS research_runs (
    run_id TEXT PRIMARY KEY CHECK (length(run_id) = 64),
    payload JSONB NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS system_state (
    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    revision BIGINT NOT NULL DEFAULT 0 CHECK (revision >= 0),
    paused BOOLEAN NOT NULL DEFAULT TRUE,
    mode TEXT NOT NULL DEFAULT 'research' CHECK (mode = 'research'),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO system_state(singleton) VALUES(TRUE) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS system_audit (
    revision BIGINT PRIMARY KEY,
    paused BOOLEAN NOT NULL,
    actor TEXT NOT NULL CHECK (length(actor) BETWEEN 1 AND 128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
