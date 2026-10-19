-- Lytio Growth & Feedback v1.0 Stage 2A: growth attribution events.
-- Additive only. No existing rows are modified or backfilled.

CREATE TABLE IF NOT EXISTS growth_events (
  id              BIGSERIAL PRIMARY KEY,
  client_event_id VARCHAR(100) NOT NULL UNIQUE,
  event_name      VARCHAR(60) NOT NULL,
  source          VARCHAR(120),
  campaign        VARCHAR(120),
  content         VARCHAR(120),
  referrer        VARCHAR(800),
  landing_page    VARCHAR(800),
  session_id      VARCHAR(80),
  anonymous_id    VARCHAR(80),
  user_id         BIGINT,
  project_id      BIGINT,
  is_test         BOOLEAN NOT NULL DEFAULT FALSE,
  properties      JSONB NOT NULL DEFAULT '{}'::jsonb,
  occurred_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_growth_events_client_event_id
  ON growth_events(client_event_id);
CREATE INDEX IF NOT EXISTS ix_growth_events_event_name ON growth_events(event_name);
CREATE INDEX IF NOT EXISTS ix_growth_events_user_id ON growth_events(user_id);
CREATE INDEX IF NOT EXISTS ix_growth_events_project_id ON growth_events(project_id);
CREATE INDEX IF NOT EXISTS ix_growth_events_is_test ON growth_events(is_test);
