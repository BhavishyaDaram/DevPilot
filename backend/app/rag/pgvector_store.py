"""PostgreSQL + pgvector implementation of VectorStore (table code_chunks)."""
from __future__ import annotations

from contextlib import contextmanager

from app.rag.models import SearchHit, VectorStoreError

VECTOR_DIM = 768  # Matches vector(768) in migrations/0002_pgvector.sql.
META_COLUMNS = (
    "repository_name",
    "branch",
    "file_path",
    "programming_language",
    "chunk_type",
    "function_name",
    "class_name",
    "start_line",
    "end_line",
    "content_hash",
)
FILTERABLE = {
    "repository_id",
    "branch",
    "file_path",
    "programming_language",
    "chunk_type",
    "function_name",
    "class_name",
    "content_hash",
}
INTEGER_COLUMNS = {"start_line", "end_line"}


def column_value(key: str, metadata: dict):
    """Missing integers become NULL; missing text becomes ''."""
    value = metadata.get(key)
    if key in INTEGER_COLUMNS:
        return None if value in (None, "") else int(value)
    return "" if value is None else value


def vector_literal(v: list) -> str:
    return "[" + ",".join(f"{float(x):.8g}" for x in v) + "]"


class PgVectorStore:
    def __init__(self, database_url: str = "", connect=None):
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

    @staticmethod
    def _where(repo_id: int, where: dict | None) -> tuple:
        clauses, params = ["repository_id = %s"], [int(repo_id)]
        for k, v in (where or {}).items():
            if k not in FILTERABLE:
                raise VectorStoreError(f"unsupported filter key {k!r}")
            if k == "repository_id":
                continue
            clauses.append(f"{k} = %s")
            params.append(v)
        return " AND ".join(clauses), params

    def ensure_collection(self, repo_id, embedding_model, dimension) -> None:
        if int(dimension) != VECTOR_DIM:
            raise VectorStoreError(
                f"embedding dimension {dimension} != database column vector({VECTOR_DIM}); "
                "set EMBEDDING_DIMENSION=768 or add a migration and re-index"
            )
        with self._conn() as c:
            try:
                c.execute(
                    "INSERT INTO vector_collections(repository_id, embedding_model, embedding_dimension) "
                    "VALUES (%s,%s,%s) ON CONFLICT (repository_id) DO NOTHING",
                    (int(repo_id), embedding_model, int(dimension)),
                )
            except Exception as exc:
                raise VectorStoreError(
                    f"cannot create collection for repository {repo_id} (is it registered?): {type(exc).__name__}"
                ) from exc
            row = c.execute(
                "SELECT embedding_model, embedding_dimension FROM vector_collections WHERE repository_id=%s",
                (int(repo_id),),
            ).fetchone()
        if row["embedding_model"] != embedding_model or int(row["embedding_dimension"]) != int(dimension):
            raise VectorStoreError(
                f"collection was built with {row['embedding_model']} ({row['embedding_dimension']} dims); configured "
                f"{embedding_model} ({dimension}). Re-index the repository after changing embedding settings."
            )

    def upsert(self, repo_id, ids, documents, embeddings, metadatas) -> None:
        rows = []
        for i, d, e, m in zip(ids, documents, embeddings, metadatas):
            if len(e) != VECTOR_DIM:
                raise VectorStoreError(f"embedding has {len(e)} dims, expected {VECTOR_DIM}")
            rows.append((
                int(repo_id),
                i,
                *[column_value(k, m) for k in META_COLUMNS],
                d,
                vector_literal(e),
            ))
        if not rows:
            return
        cols = ", ".join(META_COLUMNS)
        sets = ", ".join(f"{k}=EXCLUDED.{k}" for k in (*META_COLUMNS, "content", "embedding"))
        sql = (
            f"INSERT INTO code_chunks (repository_id, id, {cols}, content, embedding) "
            f"VALUES (%s, %s, {', '.join(['%s'] * len(META_COLUMNS))}, %s, %s::vector) "
            f"ON CONFLICT (repository_id, id) DO UPDATE SET {sets}"
        )
        with self._conn() as c:
            with c.cursor() as cur:
                cur.executemany(sql, rows)

    def query(self, repo_id, embedding, top_k, where=None) -> list:
        clause, params = self._where(repo_id, where)
        vec = vector_literal(embedding)
        sql = (
            f"SELECT id, content, repository_id, {', '.join(META_COLUMNS)}, (embedding <=> %s::vector) AS distance "
            f"FROM code_chunks WHERE {clause} ORDER BY embedding <=> %s::vector LIMIT %s"
        )
        with self._conn() as c:
            rows = c.execute(sql, [vec, *params, vec, int(top_k)]).fetchall()
        return [
            SearchHit(
                r["id"],
                r["content"],
                {"repository_id": r["repository_id"], **{k: "" if r[k] is None else r[k] for k in META_COLUMNS}},
                float(r["distance"]),
            )
            for r in rows
        ]

    def delete_ids(self, repo_id, ids) -> None:
        if ids:
            with self._conn() as c:
                c.execute("DELETE FROM code_chunks WHERE repository_id = %s AND id = ANY(%s)", (int(repo_id), list(ids)))

    def delete_where(self, repo_id, where) -> None:
        clause, params = self._where(repo_id, where)
        with self._conn() as c:
            c.execute(f"DELETE FROM code_chunks WHERE {clause}", params)

    def count(self, repo_id) -> int:
        self._require(repo_id)
        with self._conn() as c:
            return int(c.execute("SELECT count(*) AS n FROM code_chunks WHERE repository_id = %s", (int(repo_id),)).fetchone()["n"])

    def _require(self, repo_id) -> None:
        with self._conn() as c:
            if c.execute("SELECT 1 FROM vector_collections WHERE repository_id=%s", (int(repo_id),)).fetchone() is None:
                raise VectorStoreError(f"collection for repository {repo_id} does not exist")

    def collection_info(self, repo_id) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT embedding_model, embedding_dimension FROM vector_collections WHERE repository_id=%s", (int(repo_id),)).fetchone()
            if row is None:
                return None
            n = c.execute("SELECT count(*) AS n FROM code_chunks WHERE repository_id = %s", (int(repo_id),)).fetchone()["n"]
        return {"embedding_model": row["embedding_model"], "dimension": row["embedding_dimension"], "count": int(n)}

    def delete_collection(self, repo_id) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM code_chunks WHERE repository_id = %s", (int(repo_id),))
            c.execute("DELETE FROM vector_collections WHERE repository_id = %s", (int(repo_id),))

    def list_repository_ids(self) -> list:
        with self._conn() as c:
            return [int(r["repository_id"]) for r in c.execute("SELECT repository_id FROM vector_collections ORDER BY repository_id").fetchall()]