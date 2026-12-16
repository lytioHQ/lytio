-- User account controls: account ban and per-user AI pause, plus audit detail.
-- Additive only; nullable columns keep every existing row valid.
-- Status transitions are enforced by the backend API layer (deps.py +
-- AiSpendGuard), never by the frontend.

ALTER TABLE users ADD COLUMN IF NOT EXISTS banned_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS ban_reason VARCHAR(200);
ALTER TABLE users ADD COLUMN IF NOT EXISTS ai_paused_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN IF NOT EXISTS ai_pause_reason VARCHAR(200);

ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS detail VARCHAR(500);
