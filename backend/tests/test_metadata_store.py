"""MetadataStore contract. Runs on the SQLite test double always, and on real PostgreSQL when
DEVPILOT_TEST_DATABASE_URL points at a DISPOSABLE database whose name contains 'test'."""
import os
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from app.database.base import StoreError
from app.database.sqlite_testing import SqliteMetadataStore

PG_URL = os.getenv("DEVPILOT_TEST_DATABASE_URL", "")
try:
    import psycopg
    HAVE_PG = bool(PG_URL) and "test" in PG_URL.rsplit("/", 1)[-1]
except ImportError:
    HAVE_PG = False


class Contract:
    def make_store(self):
        raise NotImplementedError

    def reopen(self):
        raise NotImplementedError

    def setUp(self):
        self.s = self.make_store()

    def test_users(self):
        self.assertEqual(self.s.count_users(), 0)
        self.s.create_user("alice", "hash", "admin")
        self.assertEqual((self.s.get_user("alice")["role"], self.s.count_users()), ("admin", 1))
        self.assertIsNone(self.s.get_user("bob"))
        with self.assertRaises(StoreError):
            self.s.create_user("alice", "x", "user")
        with self.assertRaises(Exception):
            self.s.create_user("eve", "x", "root")

    def test_repositories(self):
        rid = self.s.add_repository("octo", "hello", "main")
        self.assertEqual(self.s.get_repository(rid)["default_branch"], "main")
        with self.assertRaises(StoreError):
            self.s.add_repository("octo", "hello", "main")
        self.s.add_repository("octo", "other", "dev")
        self.assertEqual([r["name"] for r in self.s.list_repositories()], ["hello", "other"])
        self.s.delete_repository(rid)
        self.assertIsNone(self.s.get_repository(rid))

    def test_persistence_across_instances(self):
        rid = self.s.add_repository("o", "r", "main")
        s2 = self.reopen()
        self.assertEqual((s2.schema_version() >= 1, s2.get_repository(rid)["name"]), (True, "r"))

    def test_run_lifecycle(self):
        rid = self.s.add_repository("o", "r", "main")
        self.s.create_run("run1", rid, 7, {"status": "queued", "phase": "", "x": 1})
        self.assertIsNone(self.s.get_run("run1")["finished_at"])
        self.s.save_state("run1", {"status": "running", "phase": "plan", "x": 2})
        r = self.s.get_run("run1")
        self.assertEqual((r["status"], r["phase"], r["state"]["x"], r["finished_at"]), ("running", "plan", 2, None))
        self.s.save_state("run1", {"status": "completed", "phase": "done"})
        self.assertIsNotNone(self.s.get_run("run1")["finished_at"])
        self.assertEqual(self.s.list_runs()[0]["id"], "run1")

    def test_unknown_run(self):
        self.assertIsNone(self.s.get_run("nope"))
        with self.assertRaises(StoreError):
            self.s.save_state("nope", {"status": "x"})

    def test_events_ordered_and_resumable(self):
        self.s.create_run("r", None, 1, {"status": "queued"})
        ids = [self.s.add_event("r", f"e{i}", {"i": i}) for i in range(5)]
        self.assertEqual([e["type"] for e in self.s.events_after("r")], ["e0", "e1", "e2", "e3", "e4"])
        self.assertEqual([e["data"]["i"] for e in self.s.events_after("r", ids[2])], [3, 4])
        self.assertEqual(self.s.events_after("r", ids[-1]), [])

    def test_deleting_repository_keeps_run_history(self):
        rid = self.s.add_repository("o", "r", "main")
        self.s.create_run("r1", rid, 1, {"status": "queued"})
        self.s.delete_repository(rid)
        self.assertIsNone(self.s.get_run("r1")["repository_id"])

    def test_approvals_and_idempotent_pull_requests(self):
        self.s.create_run("r1", None, 1, {"status": "queued"})
        self.s.add_approval("r1", "approved", "alice", "lgtm", "hash1")
        self.assertEqual(self.s.list_approvals("r1")[0]["actor"], "alice")
        with self.assertRaises(Exception):
            self.s.add_approval("r1", "maybe", "x")
        self.s.add_pull_request("r1", 5, "https://github.com/o/r/pull/5", "devpilot/fix")
        self.s.add_pull_request("r1", 6, "https://github.com/o/r/pull/6", "devpilot/fix")   # no-op
        prs = self.s.list_pull_requests()
        self.assertEqual((len(prs), prs[0]["number"]), (1, 5))

    def test_concurrent_writers(self):
        self.s.create_run("r", None, 1, {"status": "queued"})
        errors = []

        def work(n):
            try:
                for i in range(10):
                    self.s.add_event("r", "tick", {"n": n, "i": i})
            except Exception as exc:  # pragma: no cover
                errors.append(exc)
        ts = [threading.Thread(target=work, args=(n,)) for n in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errors, [])
        self.assertEqual(len(self.s.events_after("r", limit=1000)), 40)

    def test_index_bookkeeping(self):
        rid = self.s.add_repository("o", "r", "main")
        self.s.set_indexed_file(rid, "main", "a.py", "h1", 3)
        self.s.set_indexed_file(rid, "dev", "a.py", "h2", 1)
        self.assertEqual(self.s.get_indexed_files(rid, "main"), {"a.py": "h1"})
        self.s.set_indexed_file(rid, "main", "a.py", "h3", 4)
        self.assertEqual(self.s.get_indexed_files(rid, "main")["a.py"], "h3")
        self.s.remove_indexed_file(rid, "main", "a.py")
        self.assertEqual(self.s.get_indexed_files(rid, "main"), {})
        self.s.set_index_status(rid, "main", "ready", files_indexed=2, chunks=9, embedding_model="m")
        st = self.s.get_index_status(rid)
        self.assertEqual((st["status"], st["chunks"]), ("ready", 9))
        self.assertIsNotNone(st["last_indexed_at"])
        self.s.delete_repository(rid)
        self.assertIsNone(self.s.get_index_status(rid))      # cascade
        self.assertEqual(self.s.get_indexed_files(rid, "dev"), {})


class SqliteContractTests(Contract, unittest.TestCase):
    def make_store(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "sub" / "m.sqlite3"
        return SqliteMetadataStore(self.path)

    def reopen(self):
        return SqliteMetadataStore(self.path)

    def test_refuses_newer_schema_and_memory_path(self):
        with sqlite3.connect(self.path) as c:
            c.execute("PRAGMA user_version=99")
        with self.assertRaises(StoreError):
            SqliteMetadataStore(self.path)
        with self.assertRaises(StoreError):
            SqliteMetadataStore(":memory:")


@unittest.skipUnless(HAVE_PG, "set DEVPILOT_TEST_DATABASE_URL to a disposable *test* PostgreSQL database (with pgvector) to run")
class PostgresContractTests(Contract, unittest.TestCase):
    def make_store(self):
        from app.database.migrate import migrate
        from app.database.postgres_store import PostgresMetadataStore
        with psycopg.connect(PG_URL, autocommit=True) as c:      # disposable test DB only (name contains 'test')
            c.execute("DROP SCHEMA public CASCADE")
            c.execute("CREATE SCHEMA public")
        with psycopg.connect(PG_URL) as c:
            migrate(c)
        return PostgresMetadataStore(PG_URL)

    def reopen(self):
        from app.database.postgres_store import PostgresMetadataStore
        return PostgresMetadataStore(PG_URL)


if __name__ == "__main__":
    unittest.main()
