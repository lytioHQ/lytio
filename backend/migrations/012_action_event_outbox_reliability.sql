-- Forward-compatible retry metadata for the existing action outbox.
ALTER TABLE action_event_outbox
  ADD COLUMN IF NOT EXISTS next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  ADD COLUMN IF NOT EXISTS last_attempt_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS ix_action_event_outbox_status_next_attempt
  ON action_event_outbox (status, next_attempt_at);
