-- DevPilot schema, migration 0001: relational metadata.
CREATE TABLE repositories (
  id BIGSERIAL PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, default_branch TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE (owner, name));
CREATE TABLE runs (
  id TEXT PRIMARY KEY, repository_id BIGINT REFERENCES repositories(id) ON DELETE SET NULL,
  issue_number INTEGER, status TEXT NOT NULL, phase TEXT NOT NULL DEFAULT '', state JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), finished_at TIMESTAMPTZ);
CREATE INDEX idx_runs_created ON runs (created_at DESC);
CREATE TABLE run_events (
  id BIGSERIAL PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  type TEXT NOT NULL, data JSONB NOT NULL DEFAULT '{}', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX idx_run_events_run ON run_events (run_id, id);
CREATE TABLE approvals (
  id BIGSERIAL PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')), actor TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', state_hash TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE pull_requests (
  id BIGSERIAL PRIMARY KEY, run_id TEXT NOT NULL UNIQUE REFERENCES runs(id) ON DELETE CASCADE,
  number INTEGER, url TEXT NOT NULL, branch TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE indexed_files (
  repository_id BIGINT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE, branch TEXT NOT NULL,
  file_path TEXT NOT NULL, file_hash TEXT NOT NULL, chunk_count INTEGER NOT NULL,
  indexed_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (repository_id, branch, file_path));
CREATE TABLE index_status (
  repository_id BIGINT PRIMARY KEY REFERENCES repositories(id) ON DELETE CASCADE, branch TEXT NOT NULL,
  status TEXT NOT NULL, commit_sha TEXT NOT NULL DEFAULT '', files_indexed INTEGER NOT NULL DEFAULT 0,
  chunks INTEGER NOT NULL DEFAULT 0, embedding_model TEXT NOT NULL DEFAULT '', last_indexed_at TIMESTAMPTZ,
  error TEXT NOT NULL DEFAULT '');
