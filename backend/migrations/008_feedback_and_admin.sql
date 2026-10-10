-- Lytio Growth & Feedback v1.0 Stage 2B: feedback persistence and admin auth.
-- Additive only. The is_admin default is safe; initial admins are assigned
-- explicitly by the deployment's ADMIN_EMAILS allowlist or a manual DB review.

ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS feedback (
  id          BIGSERIAL PRIMARY KEY,
  type        VARCHAR(30) NOT NULL,
  description TEXT NOT NULL,
  page        VARCHAR(800),
  project_id  BIGINT,
  user_id     BIGINT,
  user_email  VARCHAR(255),
  status      VARCHAR(20) NOT NULL DEFAULT 'pending',
  priority    VARCHAR(5) NOT NULL DEFAULT 'P2',
  labels      JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_feedback_type ON feedback(type);
CREATE INDEX IF NOT EXISTS ix_feedback_project_id ON feedback(project_id);
CREATE INDEX IF NOT EXISTS ix_feedback_user_id ON feedback(user_id);
CREATE INDEX IF NOT EXISTS ix_feedback_status ON feedback(status);
CREATE INDEX IF NOT EXISTS ix_feedback_priority ON feedback(priority);
CREATE INDEX IF NOT EXISTS ix_users_is_admin ON users(is_admin);

