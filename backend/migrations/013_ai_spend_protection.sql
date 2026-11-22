CREATE TABLE IF NOT EXISTS ai_usage_events (
    id BIGSERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    model VARCHAR(120) NOT NULL,
    request_kind VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'reserved',
    reserved_total_tokens INTEGER NOT NULL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    total_tokens INTEGER,
    usage_missing BOOLEAN NOT NULL DEFAULT FALSE,
    reserved_cost_micros INTEGER NOT NULL DEFAULT 0,
    estimated_cost_micros INTEGER,
    actual_cost_micros INTEGER,
    rejection_reason VARCHAR(80),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_ai_usage_events_created_at
    ON ai_usage_events (created_at);
CREATE INDEX IF NOT EXISTS ix_ai_usage_events_user_created
    ON ai_usage_events (user_id, created_at);
CREATE INDEX IF NOT EXISTS ix_ai_usage_events_model_created
    ON ai_usage_events (model, created_at);
