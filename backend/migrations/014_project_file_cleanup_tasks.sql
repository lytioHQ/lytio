-- Durable cleanup tasks for uploaded workbooks whose owning project is deleted.
-- Additive only. project_id is deliberately not FK-linked so the task survives
-- deletion of the project row. saved_filename is a validated filename, never
-- an absolute path.
CREATE TABLE IF NOT EXISTS project_file_cleanup_tasks (
  id BIGSERIAL PRIMARY KEY,
  project_id INTEGER NOT NULL,
  owner_id INTEGER NOT NULL,
  saved_filename VARCHAR(500) NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0,
  next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_attempt_at TIMESTAMPTZ,
  last_error TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  processed_at TIMESTAMPTZ,
  CONSTRAINT project_file_cleanup_tasks_status_check
    CHECK (status IN ('pending', 'failed', 'completed'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_project_file_cleanup_task
  ON project_file_cleanup_tasks (project_id, owner_id, saved_filename);
CREATE INDEX IF NOT EXISTS ix_project_file_cleanup_tasks_project_id
  ON project_file_cleanup_tasks (project_id);
CREATE INDEX IF NOT EXISTS ix_project_file_cleanup_tasks_status_next_attempt
  ON project_file_cleanup_tasks (status, next_attempt_at);
CREATE INDEX IF NOT EXISTS ix_project_file_cleanup_tasks_owner
  ON project_file_cleanup_tasks (owner_id);
