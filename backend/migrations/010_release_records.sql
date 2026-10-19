-- Lytio Growth & Feedback v1.0 Stage 2F: release records.
-- A record can only be marked released by an explicit authorized action.
-- verification_status is never inferred; production_verified must be entered
-- only after actual production verification.

CREATE TABLE IF NOT EXISTS release_records (
  id                  BIGSERIAL PRIMARY KEY,
  version             VARCHAR(60) NOT NULL UNIQUE,
  title               VARCHAR(120) NOT NULL,
  notes               TEXT,
  environment         VARCHAR(20) NOT NULL DEFAULT 'local',
  status              VARCHAR(20) NOT NULL DEFAULT 'draft',
  verification_status VARCHAR(30) NOT NULL DEFAULT 'not_verified',
  feedback_ids        JSONB NOT NULL DEFAULT '[]'::jsonb,
  change_summary      TEXT,
  released_at         TIMESTAMPTZ,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_release_records_version ON release_records(version);
CREATE INDEX IF NOT EXISTS ix_release_records_environment ON release_records(environment);
CREATE INDEX IF NOT EXISTS ix_release_records_status ON release_records(status);
CREATE INDEX IF NOT EXISTS ix_release_records_verification ON release_records(verification_status);
