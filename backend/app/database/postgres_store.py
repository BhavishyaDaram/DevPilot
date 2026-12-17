"""PostgreSQL implementation of MetadataStore (psycopg 3, plain SQL, parameterised queries only).

NOTE: written against psycopg 3 / PostgreSQL 16; NOT executed in the offline build environment (no server).
tests/test_metadata_store.py runs the full contract against it when DEVPILOT_TEST_DATABASE_URL is set."""
from __future__ import annotations

import json
from contextlib import contextmanager

from app.database.base import TERMINAL, StoreError


def _plain(row: dict | None):
    if row is None:
        return None
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in row.items()}


class PostgresMetadataStore:
    def __init__(self, database_url: str, connect=None):
        if connect is None:
            import psycopg
            from psycopg.rows import dict_row
            connect = lambda: psycopg.connect(database_url, row_factory=dict_row)  # noqa: E731
        self._connect = connect

    @contextmanager
    def _conn(self):
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _one(self, sql, params=()):
        with self._conn() as c:
            return _plain(c.execute(sql, params).fetchone())

    def _all(self, sql, params=()):
        with self._conn() as c:
            return [_plain(r) for r in c.execute(sql, params).fetchall()]

    def _run(self, sql, params=()):
        with self._conn() as c:
            return c.execute(sql, params).rowcount

    def check(self) -> None:
        self._one("SELECT 1")

    def schema_version(self) -> int:
        r = self._one("SELECT COALESCE(MAX(version::int), 0) AS v FROM schema_migrations")
        return int(r["v"])

    # ---- users
    def create_user(self, username, password_hash, role) -> int:
        try:
            return self._one("INSERT INTO users(username,password_hash,role) VALUES (%s,%s,%s) RETURNING id", (username, password_hash, role))["id"]
        except Exception as exc:
            if type(exc).__name__ == "UniqueViolation":
                raise StoreError(f"user {username!r} already exists") from exc
            raise

    def get_user(self, username):
        return self._one("SELECT * FROM users WHERE username=%s", (username,))

    def count_users(self) -> int:
        return int(self._one("SELECT count(*) AS n FROM users")["n"])

    # ---- repositories
    def add_repository(self, owner, name, default_branch) -> int:
        try:
            return self._one("INSERT INTO repositories(owner,name,default_branch) VALUES (%s,%s,%s) RETURNING id",
                             (owner, name, default_branch))["id"]
        except Exception as exc:
            if type(exc).__name__ == "UniqueViolation":      # psycopg.errors.UniqueViolation
                raise StoreError(f"repository {owner}/{name} is already registered") from exc
            raise

    def get_repository(self, repo_id):
        return self._one("SELECT * FROM repositories WHERE id=%s", (repo_id,))

    def list_repositories(self):
        return self._all("SELECT * FROM repositories ORDER BY id")

    def delete_repository(self, repo_id):
        self._run("DELETE FROM repositories WHERE id=%s", (repo_id,))

    # ---- runs
    def create_run(self, run_id, repository_id, issue_number, state):
        self._run("INSERT INTO runs(id,repository_id,issue_number,status,phase,state) VALUES (%s,%s,%s,%s,%s,%s::jsonb)",
                  (run_id, repository_id, issue_number, state.get("status", "queued"), state.get("phase", ""), json.dumps(state)))

    def save_state(self, run_id, state):
        status = state.get("status", "queued")
        n = self._run("UPDATE runs SET status=%s, phase=%s, state=%s::jsonb, updated_at=now(), "
                      "finished_at=CASE WHEN %s THEN now() ELSE finished_at END WHERE id=%s",
                      (status, state.get("phase", ""), json.dumps(state), status in TERMINAL, run_id))
        if n == 0:
            raise StoreError(f"unknown run {run_id}")

    def get_run(self, run_id):
        return self._one("SELECT * FROM runs WHERE id=%s", (run_id,))

    def list_runs(self, limit=100):
        return self._all("SELECT id,repository_id,issue_number,status,phase,created_at,updated_at,finished_at "
                         "FROM runs ORDER BY created_at DESC LIMIT %s", (limit,))

    # ---- execution history
    def add_event(self, run_id, type_, data=None):
        return self._one("INSERT INTO run_events(run_id,type,data) VALUES (%s,%s,%s::jsonb) RETURNING id",
                         (run_id, type_, json.dumps(data or {})))["id"]

    def events_after(self, run_id, after_id=0, limit=500):
        rows = self._all("SELECT id,type,data,created_at FROM run_events WHERE run_id=%s AND id>%s ORDER BY id LIMIT %s",
                         (run_id, after_id, limit))
        return [{"id": r["id"], "type": r["type"], "data": r["data"], "created_at": r["created_at"]} for r in rows]

    # ---- approvals / pull requests
    def add_approval(self, run_id, decision, actor, reason="", state_hash=""):
        return self._one("INSERT INTO approvals(run_id,decision,actor,reason,state_hash) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                         (run_id, decision, actor, reason, state_hash))["id"]

    def list_approvals(self, run_id):
        return self._all("SELECT * FROM approvals WHERE run_id=%s ORDER BY id", (run_id,))

    def add_pull_request(self, run_id, number, url, branch):
        self._run("INSERT INTO pull_requests(run_id,number,url,branch) VALUES (%s,%s,%s,%s) ON CONFLICT (run_id) DO NOTHING",
                  (run_id, number, url, branch))

    def list_pull_requests(self):
        return self._all("SELECT * FROM pull_requests ORDER BY id DESC")

    # ---- indexing bookkeeping
    def get_indexed_files(self, repo_id, branch):
        rows = self._all("SELECT file_path,file_hash FROM indexed_files WHERE repository_id=%s AND branch=%s", (repo_id, branch))
        return {r["file_path"]: r["file_hash"] for r in rows}

    def set_indexed_file(self, repo_id, branch, path, file_hash, chunk_count):
        self._run("INSERT INTO indexed_files(repository_id,branch,file_path,file_hash,chunk_count) VALUES (%s,%s,%s,%s,%s) "
                  "ON CONFLICT (repository_id,branch,file_path) DO UPDATE SET file_hash=EXCLUDED.file_hash, "
                  "chunk_count=EXCLUDED.chunk_count, indexed_at=now()", (repo_id, branch, path, file_hash, chunk_count))

    def remove_indexed_file(self, repo_id, branch, path):
        self._run("DELETE FROM indexed_files WHERE repository_id=%s AND branch=%s AND file_path=%s", (repo_id, branch, path))

    def clear_indexed_files(self, repo_id):
        self._run("DELETE FROM indexed_files WHERE repository_id=%s", (repo_id,))

    def set_index_status(self, repo_id, branch, status, *, commit_sha="", files_indexed=0, chunks=0, embedding_model="", error=""):
        self._run("INSERT INTO index_status(repository_id,branch,status,commit_sha,files_indexed,chunks,embedding_model,last_indexed_at,error) "
                  "VALUES (%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN now() END,%s) "
                  "ON CONFLICT (repository_id) DO UPDATE SET branch=EXCLUDED.branch, status=EXCLUDED.status, commit_sha=EXCLUDED.commit_sha, "
                  "files_indexed=EXCLUDED.files_indexed, chunks=EXCLUDED.chunks, embedding_model=EXCLUDED.embedding_model, "
                  "last_indexed_at=EXCLUDED.last_indexed_at, error=EXCLUDED.error",
                  (repo_id, branch, status, commit_sha, files_indexed, chunks, embedding_model, status == "ready", error[:1000]))

    def get_index_status(self, repo_id):
        return self._one("SELECT * FROM index_status WHERE repository_id=%s", (repo_id,))
