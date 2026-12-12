-- Durable action-created events. Additive only.
CREATE TABLE IF NOT EXISTS action_event_outbox (
  id BIGSERIAL PRIMARY KEY,
  event_id VARCHAR(100) NOT NULL UNIQUE,
  action_id INTEGER NOT NULL,
  project_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  payload JSONB NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  processed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_action_event_outbox_event_id ON action_event_outbox (event_id);
CREATE INDEX IF NOT EXISTS ix_action_event_outbox_action_id ON action_event_outbox (action_id);
CREATE INDEX IF NOT EXISTS ix_action_event_outbox_project_id ON action_event_outbox (project_id);
CREATE INDEX IF NOT EXISTS ix_action_event_outbox_user_id ON action_event_outbox (user_id);
CREATE INDEX IF NOT EXISTS ix_action_event_outbox_status ON action_event_outbox (status);
