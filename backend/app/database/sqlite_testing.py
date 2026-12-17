"""TEST DOUBLE ONLY: a stdlib-sqlite3 implementation of the MetadataStore interface.

DevPilot runs on PostgreSQL (app/database/postgres_store.py). This class exists so the pipeline,
indexer and API logic can be unit-tested where no PostgreSQL server is available; the shared contract
tests in tests/test_metadata_store.py run against BOTH implementations when a test database is configured.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.database.base import TERMINAL, StoreError

SCHEMA_VERSION = 1
SCHEMA_V1 = """
CREATE TABLE users (
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin','user')), created_at TEXT NOT NULL);
CREATE TABLE repositories (
  id INTEGER PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, default_branch TEXT NOT NULL,
  created_at TEXT NOT NULL, UNIQUE(owner, name));
CREATE TABLE runs (
  id TEXT PRIMARY KEY, repository_id INTEGER REFERENCES repositories(id) ON DELETE SET NULL,
  issue_number INTEGER, status TEXT NOT NULL, phase TEXT NOT NULL DEFAULT '', state_json TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, finished_at TEXT);
CREATE TABLE run_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  type TEXT NOT NULL, data_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX idx_run_events_run ON run_events(run_id, id);
CREATE TABLE approvals (
  id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  decision TEXT NOT NULL CHECK (decision IN ('approved','rejected')), actor TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '', state_hash TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE pull_requests (
  id INTEGER PRIMARY KEY, run_id TEXT NOT NULL UNIQUE REFERENCES runs(id) ON DELETE CASCADE,
  number INTEGER, url TEXT NOT NULL, branch TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE indexed_files (
  repository_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE, branch TEXT NOT NULL,
  file_path TEXT NOT NULL, file_hash TEXT NOT NULL, chunk_count INTEGER NOT NULL, indexed_at TEXT NOT NULL,
  PRIMARY KEY (repository_id, branch, file_path));
CREATE TABLE index_status (
  repository_id INTEGER PRIMARY KEY REFERENCES repositories(id) ON DELETE CASCADE, branch TEXT NOT NULL,
  status TEXT NOT NULL, commit_sha TEXT NOT NULL DEFAULT '', files_indexed INTEGER NOT NULL DEFAULT 0,
  chunks INTEGER NOT NULL DEFAULT 0, embedding_model TEXT NOT NULL DEFAULT '', last_indexed_at TEXT,
  error TEXT NOT NULL DEFAULT '');
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class SqliteMetadataStore:
    def __init__(self, path: str | Path):
        if str(path) == ":memory:":
            raise StoreError("use a real file path; each call opens its own connection")
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _migrate(self) -> None:
        with self._conn() as c:
            ver = c.execute("PRAGMA user_version").fetchone()[0]
            if ver > SCHEMA_VERSION:
                raise StoreError(f"database schema v{ver} is newer than this DevPilot (v{SCHEMA_VERSION})")
            if ver == 0:
                c.execute("PRAGMA journal_mode=WAL")
                c.executescript(SCHEMA_V1)
                c.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def schema_version(self) -> int:
        with self._conn() as c:
            return c.execute("PRAGMA user_version").fetchone()[0]

    def check(self) -> None:
        with self._conn() as c:
            c.execute("SELECT 1").fetchone()

    # ---- users
    def create_user(self, username: str, password_hash: str, role: str) -> int:
        with self._conn() as c:
            try:
                return c.execute("INSERT INTO users(username,password_hash,role,created_at) VALUES(?,?,?,?)", (username, password_hash, role, _now())).lastrowid
            except sqlite3.IntegrityError:
                raise StoreError(f"user {username!r} already exists")

    def get_user(self, username: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
            return dict(r) if r else None

    def count_users(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT count(*) FROM users").fetchone()[0]

    # ---- repositories
    def add_repository(self, owner: str, name: str, default_branch: str) -> int:
        with self._conn() as c:
            try:
                return c.execute("INSERT INTO repositories(owner,name,default_branch,created_at) VALUES(?,?,?,?)",
                                 (owner, name, default_branch, _now())).lastrowid
            except sqlite3.IntegrityError:
                raise StoreError(f"repository {owner}/{name} is already registered")

    def get_repository(self, repo_id: int) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM repositories WHERE id=?", (repo_id,)).fetchone()
            return dict(r) if r else None

    def list_repositories(self) -> list:
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM repositories ORDER BY id")]

    def delete_repository(self, repo_id: int) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM repositories WHERE id=?", (repo_id,))

    # ---- runs
    def create_run(self, run_id: str, repository_id: int | None, issue_number: int, state: dict) -> None:
        now = _now()
        with self._conn() as c:
            c.execute("INSERT INTO runs(id,repository_id,issue_number,status,phase,state_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                      (run_id, repository_id, issue_number, state.get("status", "queued"), state.get("phase", ""), json.dumps(state), now, now))

    def save_state(self, run_id: str, state: dict) -> None:
        status = state.get("status", "queued")
        now = _now()
        with self._conn() as c:
            n = c.execute("UPDATE runs SET status=?, phase=?, state_json=?, updated_at=?, finished_at=CASE WHEN ? THEN ? ELSE finished_at END WHERE id=?",
                          (status, state.get("phase", ""), json.dumps(state), now, status in TERMINAL, now, run_id)).rowcount
            if n == 0:
                raise StoreError(f"unknown run {run_id}")

    def get_run(self, run_id: str) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if not r:
                return None
            d = dict(r)
            d["state"] = json.loads(d.pop("state_json"))
            return d

    def list_runs(self, limit: int = 100) -> list:
        with self._conn() as c:
            rows = c.execute("SELECT id,repository_id,issue_number,status,phase,created_at,updated_at,finished_at FROM runs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))
            return [dict(r) for r in rows]

    # ---- execution history
    def add_event(self, run_id: str, type_: str, data: dict | None = None) -> int:
        with self._conn() as c:
            return c.execute("INSERT INTO run_events(run_id,type,data_json,created_at) VALUES(?,?,?,?)",
                             (run_id, type_, json.dumps(data or {}), _now())).lastrowid

    def events_after(self, run_id: str, after_id: int = 0, limit: int = 500) -> list:
        with self._conn() as c:
            rows = c.execute("SELECT id,type,data_json,created_at FROM run_events WHERE run_id=? AND id>? ORDER BY id LIMIT ?", (run_id, after_id, limit))
            return [{"id": r["id"], "type": r["type"], "data": json.loads(r["data_json"]), "created_at": r["created_at"]} for r in rows]

    # ---- approvals and pull requests
    def add_approval(self, run_id: str, decision: str, actor: str, reason: str = "", state_hash: str = "") -> int:
        with self._conn() as c:
            return c.execute("INSERT INTO approvals(run_id,decision,actor,reason,state_hash,created_at) VALUES(?,?,?,?,?,?)",
                             (run_id, decision, actor, reason, state_hash, _now())).lastrowid

    def list_approvals(self, run_id: str) -> list:
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM approvals WHERE run_id=? ORDER BY id", (run_id,))]

    def add_pull_request(self, run_id: str, number: int | None, url: str, branch: str) -> None:
        with self._conn() as c:  # one PR per run: a second call is a no-op (idempotent)
            c.execute("INSERT OR IGNORE INTO pull_requests(run_id,number,url,branch,created_at) VALUES(?,?,?,?,?)",
                      (run_id, number, url, branch, _now()))

    def list_pull_requests(self) -> list:
        with self._conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM pull_requests ORDER BY id DESC")]

    # ---- indexing bookkeeping
    def get_indexed_files(self, repo_id: int, branch: str) -> dict:
        with self._conn() as c:
            rows = c.execute("SELECT file_path,file_hash FROM indexed_files WHERE repository_id=? AND branch=?", (repo_id, branch))
            return {r["file_path"]: r["file_hash"] for r in rows}

    def set_indexed_file(self, repo_id: int, branch: str, path: str, file_hash: str, chunk_count: int) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO indexed_files(repository_id,branch,file_path,file_hash,chunk_count,indexed_at) VALUES(?,?,?,?,?,?)",
                      (repo_id, branch, path, file_hash, chunk_count, _now()))

    def remove_indexed_file(self, repo_id: int, branch: str, path: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM indexed_files WHERE repository_id=? AND branch=? AND file_path=?", (repo_id, branch, path))

    def clear_indexed_files(self, repo_id: int) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM indexed_files WHERE repository_id=?", (repo_id,))

    def set_index_status(self, repo_id: int, branch: str, status: str, *, commit_sha: str = "", files_indexed: int = 0,
                         chunks: int = 0, embedding_model: str = "", error: str = "") -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO index_status(repository_id,branch,status,commit_sha,files_indexed,chunks,embedding_model,last_indexed_at,error) VALUES(?,?,?,?,?,?,?,?,?)",
                      (repo_id, branch, status, commit_sha, files_indexed, chunks, embedding_model, _now() if status == "ready" else None, error[:1000]))

    def get_index_status(self, repo_id: int) -> dict | None:
        with self._conn() as c:
            r = c.execute("SELECT * FROM index_status WHERE repository_id=?", (repo_id,)).fetchone()
            return dict(r) if r else None
