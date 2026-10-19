-- Lytio Growth & Feedback v1.0 Stage 2D: first-party error reports.
-- No stack traces or raw workbook content are stored. Secrets are redacted
-- before persistence and route query strings are removed.

CREATE TABLE IF NOT EXISTS error_reports (
  id               BIGSERIAL PRIMARY KEY,
  fingerprint      VARCHAR(64) NOT NULL UNIQUE,
  category         VARCHAR(20) NOT NULL,
  message          VARCHAR(500) NOT NULL,
  route            VARCHAR(800),
  user_id          BIGINT,
  user_agent_hash  VARCHAR(64),
  occurrence_count INTEGER NOT NULL DEFAULT 1,
  occurred_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_error_reports_fingerprint ON error_reports(fingerprint);
CREATE INDEX IF NOT EXISTS ix_error_reports_category ON error_reports(category);
CREATE INDEX IF NOT EXISTS ix_error_reports_user_id ON error_reports(user_id);
