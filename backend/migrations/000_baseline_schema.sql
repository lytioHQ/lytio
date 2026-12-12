-- Pre-Growth baseline tables that migrations 001+ were historically expected to
-- inherit from an initialized database. Idempotent so existing databases only
-- gain missing indexes and constraints.

CREATE TABLE IF NOT EXISTS users (
  id BIGSERIAL PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(255) NOT NULL,
  hashed_password VARCHAR(255) NOT NULL,
  plan VARCHAR(20) NOT NULL,
  is_admin BOOLEAN NOT NULL DEFAULT FALSE,
  trial_started_at TIMESTAMPTZ DEFAULT now(),
  trial_ends_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users (email);
CREATE INDEX IF NOT EXISTS ix_users_id ON users (id);
CREATE INDEX IF NOT EXISTS ix_users_email ON users (email);
CREATE INDEX IF NOT EXISTS ix_users_is_admin ON users (is_admin);

CREATE TABLE IF NOT EXISTS projects (
  id BIGSERIAL PRIMARY KEY,
  owner_id INTEGER NOT NULL REFERENCES users(id),
  title VARCHAR(200) NOT NULL,
  industry VARCHAR(50) NOT NULL DEFAULT 'sales',
  language VARCHAR(10) NOT NULL DEFAULT 'zh',
  original_filename VARCHAR(500),
  saved_filename VARCHAR(500),
  schema_mapping JSONB,
  status VARCHAR(20) NOT NULL DEFAULT 'draft',
  latest_summary VARCHAR(5000),
  latest_result_json TEXT,
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now(),
  last_opened_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_projects_id ON projects (id);
CREATE INDEX IF NOT EXISTS ix_projects_owner_id ON projects (owner_id);

CREATE TABLE IF NOT EXISTS analysis_runs (
  id BIGSERIAL PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES projects(id),
  business_health_score INTEGER,
  summary TEXT,
  result_json TEXT,
  is_legacy BOOLEAN DEFAULT FALSE,
  analysis_type VARCHAR(30) NOT NULL DEFAULT 'health_scan',
  analysis_direction VARCHAR(50) NOT NULL DEFAULT 'overview',
  parent_run_id INTEGER REFERENCES analysis_runs(id),
  dataset_version VARCHAR(500),
  purpose VARCHAR(50),
  comparison_result TEXT,
  status VARCHAR(20) NOT NULL DEFAULT 'completed',
  created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_analysis_runs_id ON analysis_runs (id);
CREATE INDEX IF NOT EXISTS ix_analysis_runs_project_id ON analysis_runs (project_id);
CREATE INDEX IF NOT EXISTS ix_analysis_runs_parent_run_id ON analysis_runs (parent_run_id);

CREATE TABLE IF NOT EXISTS audit_logs (
  id BIGSERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL,
  event VARCHAR(50) NOT NULL,
  project_id INTEGER,
  "timestamp" TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_audit_logs_id ON audit_logs (id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_user_id ON audit_logs (user_id);

CREATE TABLE IF NOT EXISTS analysis_jobs (
  id BIGSERIAL PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  project_id INTEGER NOT NULL REFERENCES projects(id),
  idempotency_key VARCHAR(200) NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'queued',
  analysis_type VARCHAR(30) NOT NULL,
  analysis_direction VARCHAR(50) NOT NULL,
  request_json TEXT,
  error_code VARCHAR(50),
  error_message VARCHAR(500),
  result_run_id INTEGER REFERENCES analysis_runs(id),
  created_at TIMESTAMPTZ DEFAULT now(),
  started_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_analysis_jobs_id ON analysis_jobs (id);
CREATE INDEX IF NOT EXISTS ix_analysis_jobs_user_id ON analysis_jobs (user_id);
CREATE INDEX IF NOT EXISTS ix_analysis_jobs_project_id ON analysis_jobs (project_id);
CREATE INDEX IF NOT EXISTS ix_analysis_jobs_idempotency_key ON analysis_jobs (idempotency_key);
CREATE INDEX IF NOT EXISTS ix_analysis_jobs_status ON analysis_jobs (status);
CREATE UNIQUE INDEX IF NOT EXISTS uq_analysis_jobs_idempotency_key
  ON analysis_jobs (idempotency_key);
CREATE UNIQUE INDEX IF NOT EXISTS uq_analysis_jobs_active_direction
  ON analysis_jobs (project_id, analysis_direction)
  WHERE status IN ('queued', 'running');
