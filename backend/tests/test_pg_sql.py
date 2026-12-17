"""Verifies the SQL that the PostgreSQL stores generate WITHOUT a server: parameterisation, scoping,
whitelisting, placeholder/parameter counts and migration logic. This does NOT prove the SQL runs on a real
PostgreSQL; that is what the opt-in contract tests (DEVPILOT_TEST_DATABASE_URL) are for."""
import hashlib
import re
import tempfile
import unittest
from pathlib import Path

from app.database.base import StoreError
from app.database.migrate import MIGRATIONS_DIR, MigrationError, discover, migrate
from app.database.postgres_store import PostgresMetadataStore
from app.rag.models import VectorStoreError
from app.rag.pgvector_store import FILTERABLE, META_COLUMNS, VECTOR_DIM, PgVectorStore, vector_literal


class Result:
    def __init__(self, rows=None, rowcount=1):
        self.rows, self.rowcount = rows or [], rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=()):
        self.last = self.conn.execute(sql, params)

    def executemany(self, sql, rows):
        self.conn.many.append((sql, [list(r) for r in rows]))

    def fetchall(self):
        return self.last.fetchall()


class FakeConn:
    def __init__(self, results=None, fail_on=None):
        self.log, self.many, self.results, self.fail_on = [], [], list(results or []), fail_on
        self.commits = self.rollbacks = 0
        self.closed = False

    def execute(self, sql, params=()):
        self.log.append((sql, list(params) if not isinstance(params, list) else params))
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("boom")
        return self.results.pop(0) if self.results else Result()

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


def vstore(conn):
    return PgVectorStore(connect=lambda: conn)


class PgVectorSqlTests(unittest.TestCase):
    def test_dimension_mismatch_fails_before_any_sql(self):
        conn = FakeConn()
        with self.assertRaises(VectorStoreError) as cm:
            vstore(conn).ensure_collection(1, "m", 256)
        self.assertIn("768", str(cm.exception))
        self.assertEqual(conn.log, [])

    def test_ensure_collection_detects_model_change(self):
        conn = FakeConn([Result(), Result([{"embedding_model": "old", "embedding_dimension": 768}])])
        with self.assertRaises(VectorStoreError) as cm:
            vstore(conn).ensure_collection(1, "new", 768)
        self.assertIn("Re-index", str(cm.exception))

    def test_query_is_scoped_and_parameterised(self):
        conn = FakeConn([Result([])])
        vstore(conn).query(7, [0.5] * 768, 5, {"branch": "main", "file_path": "x'; DROP TABLE code_chunks; --"})
        sql, params = conn.log[0]
        self.assertIn("repository_id = %s", sql)
        self.assertIn("ORDER BY embedding <=> %s::vector", sql)
        self.assertNotIn("DROP TABLE", sql)                         # hostile VALUE only ever travels as a parameter
        self.assertEqual(sql.count("%s"), len(params))
        self.assertEqual((params[1], params[-1]), (7, 5))
        self.assertIn("x'; DROP TABLE code_chunks; --", params)

    def test_filter_keys_are_whitelisted(self):
        for key in ["file_path; DROP TABLE x", "embedding", "content", "1=1 OR file_path"]:
            with self.subTest(key=key), self.assertRaises(VectorStoreError):
                vstore(FakeConn()).query(1, [0.0] * 768, 3, {key: "v"})
        self.assertTrue({"branch", "file_path", "chunk_type"} <= FILTERABLE)

    def test_caller_cannot_override_repository_scope(self):
        conn = FakeConn([Result([])])
        vstore(conn).query(1, [0.0] * 768, 3, {"repository_id": 99})
        sql, params = conn.log[0]
        self.assertEqual(sql.count("repository_id = %s"), 1)
        self.assertIn(1, params)
        self.assertNotIn(99, params)

    def test_delete_where_is_scoped(self):
        conn = FakeConn()
        vstore(conn).delete_where(3, {"branch": "main", "file_path": "a.py"})
        sql, params = conn.log[0]
        self.assertTrue(sql.startswith("DELETE FROM code_chunks WHERE repository_id = %s"))
        self.assertEqual(params, [3, "main", "a.py"])

    def test_upsert_placeholders_match_row_and_dimension_checked(self):
        conn = FakeConn()
        meta = {k: None for k in META_COLUMNS} | {"branch": "main", "file_path": "a.py", "start_line": 1, "end_line": 3}
        vstore(conn).upsert(2, ["c1"], ["text"], [[0.1] * 768], [meta])
        sql, rows = conn.many[0]
        row = rows[0]
        self.assertEqual(sql.count("%s"), len(row))
        self.assertEqual((row[0], row[1]), (2, "c1"))
        self.assertEqual(row[2], "")                                # None metadata stored as '' (NOT NULL columns)
        self.assertTrue(row[-1].startswith("[") and row[-1].count(",") == 767)
        self.assertIn("ON CONFLICT (repository_id, id) DO UPDATE", sql)
        with self.assertRaises(VectorStoreError):
            vstore(FakeConn()).upsert(2, ["c"], ["t"], [[0.1] * 10], [meta])

    def test_missing_collection(self):
        with self.assertRaises(VectorStoreError):
            vstore(FakeConn([Result([])])).count(99)

    def test_vector_literal(self):
        self.assertEqual(vector_literal([1, 0.5, -2]), "[1,0.5,-2]")


class PostgresStoreSqlTests(unittest.TestCase):
    def store(self, conn):
        return PostgresMetadataStore("unused", connect=lambda: conn)

    def test_values_never_enter_sql_text(self):
        conn = FakeConn([Result([{"id": 1}])])
        self.store(conn).add_repository("o'; DROP TABLE runs;--", "r", "main")
        sql, params = conn.log[0]
        self.assertNotIn("DROP", sql)
        self.assertEqual(sql.count("%s"), len(params))
        self.assertTrue(conn.closed and conn.commits == 1)

    def test_unknown_run_raises_and_failure_rolls_back(self):
        with self.assertRaises(StoreError):
            self.store(FakeConn([Result(rowcount=0)])).save_state("nope", {"status": "x"})
        conn = FakeConn(fail_on="INSERT INTO run_events")
        with self.assertRaises(RuntimeError):
            self.store(conn).add_event("r", "t", {})
        self.assertEqual((conn.rollbacks, conn.commits, conn.closed), (1, 0, True))

    def test_datetimes_become_iso_strings_and_events_keep_json(self):
        import datetime
        ts = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
        conn = FakeConn([Result([{"id": 1, "type": "t", "data": {"a": 1}, "created_at": ts}])])
        ev = self.store(conn).events_after("r")[0]
        self.assertEqual((ev["created_at"], ev["data"]), ("2026-01-01T00:00:00+00:00", {"a": 1}))

    def test_pull_request_insert_is_idempotent_sql(self):
        conn = FakeConn()
        self.store(conn).add_pull_request("r", 1, "u", "b")
        self.assertIn("ON CONFLICT (run_id) DO NOTHING", conn.log[0][0])


class MigrationTests(unittest.TestCase):
    def mig_dir(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for n, c in files.items():
            (Path(tmp.name) / n).write_text(c)
        return Path(tmp.name)

    def test_applies_in_order_and_records_checksum(self):
        d = self.mig_dir({"0002_b.sql": "SELECT 2;", "0001_a.sql": "SELECT 1;"})
        conn = FakeConn([Result(), Result([])])           # CREATE TABLE ..., SELECT version -> none applied
        self.assertEqual(migrate(conn, d), ["0001", "0002"])
        inserts = [p for s, p in conn.log if s.startswith("INSERT INTO schema_migrations")]
        self.assertEqual([i[0] for i in inserts], ["0001", "0002"])
        self.assertEqual(inserts[0][2], hashlib.sha256(b"SELECT 1;").hexdigest())

    def test_skips_applied_and_detects_edited_migration(self):
        d = self.mig_dir({"0001_a.sql": "SELECT 1;"})
        ok = hashlib.sha256(b"SELECT 1;").hexdigest()
        conn = FakeConn([Result(), Result([("0001", ok)])])
        self.assertEqual(migrate(conn, d), [])
        with self.assertRaises(MigrationError):
            migrate(FakeConn([Result(), Result([("0001", "different")])]), d)

    def test_failed_migration_rolls_back(self):
        d = self.mig_dir({"0001_a.sql": "BAD SQL;"})
        conn = FakeConn([Result(), Result([])], fail_on="BAD SQL")
        with self.assertRaises(MigrationError):
            migrate(conn, d)
        self.assertGreaterEqual(conn.rollbacks, 1)

    def test_bad_names_and_duplicates(self):
        with self.assertRaises(MigrationError):
            discover(self.mig_dir({"init.sql": ""}))
        with self.assertRaises(MigrationError):
            discover(self.mig_dir({"0001_a.sql": "", "0001_b.sql": ""}))


class MigrationFilesConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.sql = {v: s for v, _, s, _ in discover(MIGRATIONS_DIR)}

    def test_versions_and_pgvector_setup(self):
        self.assertEqual(sorted(self.sql), ["0001", "0002", "0003"])
        s = self.sql["0002"]
        for needle in ["CREATE EXTENSION IF NOT EXISTS vector", "USING hnsw", "vector_cosine_ops", "code_chunks"]:
            self.assertIn(needle, s)

    def test_vector_dimension_is_consistent_everywhere(self):
        self.assertIn(f"vector({VECTOR_DIM})", self.sql["0002"])
        cfg = (Path(__file__).resolve().parents[1] / "app/core/config.py").read_text()
        self.assertRegex(cfg, rf"embedding_dimension: int = {VECTOR_DIM}\b")
        env = (Path(__file__).resolve().parents[2] / ".env.example").read_text()
        self.assertIn(f"EMBEDDING_DIMENSION={VECTOR_DIM}", env)

    def test_every_metadata_column_exists_in_the_migration(self):
        table = re.search(r"CREATE TABLE code_chunks \((.*?)\);", self.sql["0002"], re.S).group(1)
        for col in (*META_COLUMNS, "content", "embedding", "repository_id", "id"):
            self.assertRegex(table, rf"\b{col}\b")

    def test_tables_used_by_the_metadata_store_exist(self):
        s = self.sql["0001"]
        for t in ["repositories", "runs", "run_events", "approvals", "pull_requests", "indexed_files", "index_status"]:
            self.assertIn(f"CREATE TABLE {t} ", s)
        self.assertIn("CREATE TABLE users ", self.sql["0003"])


if __name__ == "__main__":
    unittest.main()
