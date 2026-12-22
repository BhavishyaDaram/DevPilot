"""PostgreSQL implementation of MetadataStore using psycopg 3 and parameterized SQL."""
from __future__ import annotations

import json
from contextlib import contextmanager

from app.database.base import TERMINAL, StoreError


def _serialize_row(row: dict | None) -> dict | None:
    if row is None:
        return None
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in row.items()}


class PostgresMetadataStore:
    def __init__(self, database_url: str, connect=None):
        if connect is None:
            import psycopg
            from psycopg.rows import dict_row

            def connect():
                return psycopg.connect(database_url, row_factory=dict_row)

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

    def _one(self, sql: str, params=()):
        with self._conn() as conn:
            return _serialize_row(conn.execute(sql, params).fetchone())

    def _all(self, sql: str, params=()):
        with self._conn() as conn:
            return [_serialize_row(row) for row in conn.execute(sql, params).fetchall()]

    def _run(self, sql: str, params=()):
        with self._conn() as conn:
            return conn.execute(sql, params).rowcount

    def check(self) -> None:
        self._one("SELECT 1")

    def schema_version(self) -> int:
        row = self._one("SELECT COALESCE(MAX(version::int), 0) AS v FROM schema_migrations")
        return int(row["v"])

    def create_user(self, username: str, password_hash: str, role: str) -> int:
        try:
            return self._one(
                "INSERT INTO users(username,password_hash,role) VALUES (%s,%s,%s) RETURNING id",
                (username, password_hash, role),
            )["id"]
        except Exception as exc:
            if type(exc).__name__ == "UniqueViolation":
                raise StoreError(f"user {username!r} already exists") from exc
            raise

    def get_user(self, username: str) -> dict | None:
        return self._one("SELECT * FROM users WHERE username=%s", (username,))

    def count_users(self) -> int:
        return int(self._one("SELECT count(*) AS n FROM users")["n"])

    def add_repository(self, owner: str, name: str, default_branch: str) -> int:
        try:
            return self._one(
                "INSERT INTO repositories(owner,name,default_branch) VALUES (%s,%s,%s) RETURNING id",
                (owner, name, default_branch),
            )["id"]
        except Exception as exc:
            if type(exc).__name__ == "UniqueViolation":
                raise StoreError(f"repository {owner}/{name} is already registered") from exc
            raise

    def get_repository(self, repo_id: int) -> dict | None:
        return self._one("SELECT * FROM repositories WHERE id=%s", (repo_id,))

    def list_repositories(self) -> list:
        return self._all("SELECT * FROM repositories ORDER BY id")

    def delete_repository(self, repo_id: int) -> None:
        self._run("DELETE FROM repositories WHERE id=%s", (repo_id,))

    def create_run(self, run_id: str, repository_id: int | None, issue_number: int, state: dict) -> None:
        self._run(
            "INSERT INTO runs(id,repository_id,issue_number,status,phase,state) VALUES (%s,%s,%s,%s,%s,%s::jsonb)",
            (run_id, repository_id, issue_number, state.get("status", "queued"), state.get("phase", ""), json.dumps(state)),
        )

    def save_state(self, run_id: str, state: dict) -> None:
        status = state.get("status", "queued")
        updated = self._run(
            "UPDATE runs SET status=%s, phase=%s, state=%s::jsonb, updated_at=now(), "
            "finished_at=CASE WHEN %s THEN now() ELSE finished_at END WHERE id=%s",
            (status, state.get("phase", ""), json.dumps(state), status in TERMINAL, run_id),
        )
        if updated == 0:
            raise StoreError(f"unknown run {run_id}")

    def get_run(self, run_id: str) -> dict | None:
        return self._one("SELECT * FROM runs WHERE id=%s", (run_id,))

    def list_runs(self, limit: int = 100) -> list:
        return self._all(
            "SELECT id,repository_id,issue_number,status,phase,created_at,updated_at,finished_at "
            "FROM runs ORDER BY created_at DESC LIMIT %s",
            (limit,),
        )

    def add_event(self, run_id: str, type_: str, data: dict | None = None) -> int:
        return self._one(
            "INSERT INTO run_events(run_id,type,data) VALUES (%s,%s,%s::jsonb) RETURNING id",
            (run_id, type_, json.dumps(data or {})),
        )["id"]

    def events_after(self, run_id: str, after_id: int = 0, limit: int = 500) -> list:
        rows = self._all(
            "SELECT id,type,data,created_at FROM run_events WHERE run_id=%s AND id>%s ORDER BY id LIMIT %s",
            (run_id, after_id, limit),
        )
        return [{"id": r["id"], "type": r["type"], "data": r["data"], "created_at": r["created_at"]} for r in rows]

    def add_approval(self, run_id: str, decision: str, actor: str, reason: str = "", state_hash: str = "") -> int:
        return self._one(
            "INSERT INTO approvals(run_id,decision,actor,reason,state_hash) VALUES (%s,%s,%s,%s,%s) RETURNING id",
            (run_id, decision, actor, reason, state_hash),
        )["id"]

    def list_approvals(self, run_id: str) -> list:
        return self._all("SELECT * FROM approvals WHERE run_id=%s ORDER BY id", (run_id,))

    def add_pull_request(self, run_id: str, number: int | None, url: str, branch: str) -> None:
        self._run(
            "INSERT INTO pull_requests(run_id,number,url,branch) VALUES (%s,%s,%s,%s) ON CONFLICT (run_id) DO NOTHING",
            (run_id, number, url, branch),
        )

    def list_pull_requests(self) -> list:
        return self._all("SELECT * FROM pull_requests ORDER BY id DESC")

    def get_indexed_files(self, repo_id: int, branch: str) -> dict:
        rows = self._all("SELECT file_path,file_hash FROM indexed_files WHERE repository_id=%s AND branch=%s", (repo_id, branch))
        return {r["file_path"]: r["file_hash"] for r in rows}

    def set_indexed_file(self, repo_id: int, branch: str, path: str, file_hash: str, chunk_count: int) -> None:
        self._run(
            "INSERT INTO indexed_files(repository_id,branch,file_path,file_hash,chunk_count) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (repository_id,branch,file_path) DO UPDATE SET file_hash=EXCLUDED.file_hash, "
            "chunk_count=EXCLUDED.chunk_count, indexed_at=now()",
            (repo_id, branch, path, file_hash, chunk_count),
        )

    def remove_indexed_file(self, repo_id: int, branch: str, path: str) -> None:
        self._run("DELETE FROM indexed_files WHERE repository_id=%s AND branch=%s AND file_path=%s", (repo_id, branch, path))

    def clear_indexed_files(self, repo_id: int) -> None:
        self._run("DELETE FROM indexed_files WHERE repository_id=%s", (repo_id,))

    def set_index_status(
        self,
        repo_id: int,
        branch: str,
        status: str,
        *,
        commit_sha: str = "",
        files_indexed: int = 0,
        chunks: int = 0,
        embedding_model: str = "",
        error: str = "",
    ) -> None:
        self._run(
            "INSERT INTO index_status(repository_id,branch,status,commit_sha,files_indexed,chunks,embedding_model,last_indexed_at,error) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN now() END,%s) "
            "ON CONFLICT (repository_id) DO UPDATE SET branch=EXCLUDED.branch, status=EXCLUDED.status, commit_sha=EXCLUDED.commit_sha, "
            "files_indexed=EXCLUDED.files_indexed, chunks=EXCLUDED.chunks, embedding_model=EXCLUDED.embedding_model, "
            "last_indexed_at=EXCLUDED.last_indexed_at, error=EXCLUDED.error",
            (repo_id, branch, status, commit_sha, files_indexed, chunks, embedding_model, status == "ready", error[:1000]),
        )

    def get_index_status(self, repo_id: int) -> dict | None:
        return self._one("SELECT * FROM index_status WHERE repository_id=%s", (repo_id,))
