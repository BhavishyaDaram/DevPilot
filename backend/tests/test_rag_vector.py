import tempfile
import unittest
from pathlib import Path

from app.rag.embeddings import EmbeddingError, GeminiEmbedder, HashingEmbedder
from app.rag.models import Chunk, IsolationError, SearchHit, VectorStoreError
from app.rag.testing import InMemoryVectorStore
from app.rag.vector_service import VectorService

import os

PG_URL = os.getenv("DEVPILOT_TEST_DATABASE_URL", "")
try:
    import psycopg
    HAVE_PG = bool(PG_URL) and "test" in PG_URL.rsplit("/", 1)[-1]
except ImportError:
    HAVE_PG = False



class VectorStoreContract:
    """Behaviour every VectorStore must have. Runs on the test double always, and on real PostgreSQL+pgvector when DEVPILOT_TEST_DATABASE_URL is set."""

    DIM = 4

    def vec(self, *xs):
        return list(xs) + [0.0] * (self.DIM - len(xs))

    def make_store(self):
        raise NotImplementedError

    def reopen(self):
        raise NotImplementedError

    def setUp(self):
        self.store = self.make_store()
        self.store.ensure_collection(1, "m", self.DIM)
        self.store.upsert(1, ["a", "b", "c"], ["doc a", "doc b", "doc c"],
                          [self.vec(1, 0, 0, 0), self.vec(0, 1, 0, 0), self.vec(0.9, 0.1, 0, 0)],
                          [{"repository_id": 1, "branch": "main", "file_path": "x.py", "chunk_type": "function"},
                           {"repository_id": 1, "branch": "main", "file_path": "y.py", "chunk_type": "class"},
                           {"repository_id": 1, "branch": "dev", "file_path": "x.py", "chunk_type": "function"}])

    def test_similarity_order_and_score(self):
        hits = self.store.query(1, self.vec(1, 0, 0, 0), 3)
        self.assertEqual([h.id for h in hits], ["a", "c", "b"])
        self.assertAlmostEqual(hits[0].score, 1.0, places=3)
        self.assertLess(hits[2].score, hits[1].score)

    def test_top_k(self):
        self.assertEqual(len(self.store.query(1, self.vec(1, 0, 0, 0), 2)), 2)

    def test_metadata_filters(self):
        self.assertEqual({h.id for h in self.store.query(1, self.vec(1, 0, 0, 0), 10, {"branch": "main"})}, {"a", "b"})
        self.assertEqual([h.id for h in self.store.query(1, self.vec(1, 0, 0, 0), 10, {"branch": "main", "chunk_type": "class"})], ["b"])
        self.assertEqual(self.store.query(1, self.vec(1, 0, 0, 0), 10, {"file_path": "nope.py"}), [])

    def test_upsert_updates_existing_id(self):
        self.store.upsert(1, ["a"], ["new text"], [self.vec(0, 0, 1, 0)], [{"repository_id": 1, "branch": "main", "file_path": "x.py", "chunk_type": "function"}])
        self.assertEqual(self.store.count(1), 3)
        top = self.store.query(1, self.vec(0, 0, 1, 0), 1)[0]
        self.assertEqual((top.id, top.text), ("a", "new text"))

    def test_delete_where_and_ids(self):
        self.store.delete_where(1, {"branch": "main", "file_path": "x.py"})
        self.assertEqual({h.id for h in self.store.query(1, self.vec(1, 0, 0, 0), 10)}, {"b", "c"})
        self.store.delete_ids(1, ["b"])
        self.assertEqual(self.store.count(1), 1)

    def test_collections_are_isolated(self):
        self.store.ensure_collection(2, "m", self.DIM)
        self.store.upsert(2, ["z"], ["other repo"], [self.vec(1, 0, 0, 0)], [{"repository_id": 2, "branch": "main", "file_path": "x.py"}])
        self.assertEqual([h.id for h in self.store.query(2, self.vec(1, 0, 0, 0), 10)], ["z"])
        self.assertNotIn("z", [h.id for h in self.store.query(1, self.vec(1, 0, 0, 0), 10)])
        self.assertEqual(self.store.list_repository_ids(), [1, 2])
        self.store.delete_collection(2)
        self.assertEqual(self.store.count(1), 3)
        self.assertIsNone(self.store.collection_info(2))

    def test_model_or_dimension_mismatch_is_refused(self):
        with self.assertRaises(VectorStoreError):
            self.store.ensure_collection(1, "other-model", self.DIM)
        with self.assertRaises(VectorStoreError):
            self.store.ensure_collection(1, "m", self.DIM + 1)

    def test_missing_collection(self):
        with self.assertRaises(VectorStoreError):
            self.store.count(99)

    def test_persists_across_restart(self):
        reopened = self.reopen()
        self.assertEqual(reopened.count(1), 3)
        self.assertEqual(reopened.query(1, self.vec(1, 0, 0, 0), 1)[0].id, "a")
        self.assertEqual(reopened.collection_info(1)["embedding_model"], "m")


class InMemoryContractTests(VectorStoreContract, unittest.TestCase):
    def make_store(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "v.json"
        return InMemoryVectorStore(self.path)

    def reopen(self):
        return InMemoryVectorStore(self.path)

    def test_wrong_embedding_length_rejected(self):
        with self.assertRaises(VectorStoreError):
            self.store.upsert(1, ["q"], ["t"], [[1.0, 2.0]], [{"repository_id": 1}])


@unittest.skipUnless(HAVE_PG, "set DEVPILOT_TEST_DATABASE_URL to a disposable *test* PostgreSQL+pgvector database: the SAME contract then runs against real pgvector")
class PgVectorContractTests(VectorStoreContract, unittest.TestCase):
    DIM = 768

    def make_store(self):
        from app.database.migrate import migrate
        from app.rag.pgvector_store import PgVectorStore
        with psycopg.connect(PG_URL, autocommit=True) as c:
            c.execute("DROP SCHEMA public CASCADE")
            c.execute("CREATE SCHEMA public")
        with psycopg.connect(PG_URL) as c:
            migrate(c)
            for i in (1, 2):
                c.execute("INSERT INTO repositories(id, owner, name, default_branch) VALUES (%s, 'o', %s, 'main')", (i, f"r{i}"))
            c.commit()
        return PgVectorStore(PG_URL)

    def reopen(self):
        from app.rag.pgvector_store import PgVectorStore
        return PgVectorStore(PG_URL)


def chunk(repo, path, text, branch="main", **meta):
    return Chunk(f"{repo}:{path}:{abs(hash(text))}", text,
                 {"repository_id": repo, "branch": branch, "file_path": path, "chunk_type": "function", **meta})


class VectorServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.svc = VectorService(InMemoryVectorStore(Path(self.tmp.name) / "v.json"), HashingEmbedder(128))

    def test_upsert_and_semantic_search(self):
        self.svc.upsert_chunks(1, [chunk(1, "a.py", "def validate_email(email): check the email address"),
                                   chunk(1, "b.py", "def compute_tax(amount): tax on the order total")])
        hits = self.svc.search(1, "validate email address", top_k=2)
        self.assertEqual(hits[0].metadata["file_path"], "a.py")
        self.assertGreater(hits[0].score, hits[1].score)

    def test_search_is_always_scoped_to_one_repository(self):
        self.svc.upsert_chunks(1, [chunk(1, "same.py", "def f(): validate email")])
        self.svc.upsert_chunks(2, [chunk(2, "same.py", "def f(): validate email")])
        for rid in (1, 2):
            hits = self.svc.search(rid, "validate email", top_k=10, filters={"repository_id": 3})  # override attempt
            self.assertTrue(hits and all(h.metadata["repository_id"] == rid for h in hits))

    def test_chunk_tagged_for_another_repository_is_refused(self):
        with self.assertRaises(IsolationError):
            self.svc.upsert_chunks(1, [chunk(2, "a.py", "x")])

    def test_leaky_store_is_caught(self):
        class Leaky(InMemoryVectorStore):
            def query(self, repo_id, embedding, top_k, where=None):
                return [SearchHit("evil", "t", {"repository_id": 99}, 0.0)]
        svc = VectorService(Leaky(), HashingEmbedder(128))
        svc.ensure(1)
        with self.assertRaises(IsolationError):
            svc.search(1, "anything")

    def test_embedding_failure_leaves_collection_untouched(self):
        class Boom(HashingEmbedder):
            def embed_documents(self, texts):
                raise EmbeddingError("rate limited", True)
        svc = VectorService(self.svc.store, Boom(128))
        self.svc.upsert_chunks(1, [chunk(1, "a.py", "keep me")])
        with self.assertRaises(EmbeddingError):
            svc.upsert_chunks(1, [chunk(1, "b.py", "new")])
        self.assertEqual(self.svc.store.count(1), 1)

    def test_delete_file_and_drop(self):
        self.svc.upsert_chunks(1, [chunk(1, "a.py", "alpha"), chunk(1, "b.py", "beta")])
        self.svc.delete_file(1, "main", "a.py")
        self.assertEqual([h.metadata["file_path"] for h in self.svc.search(1, "alpha beta")], ["b.py"])
        self.svc.drop_repository(1)
        self.assertIsNone(self.svc.stats(1))

    def test_switching_embedding_model_requires_reindex(self):
        self.svc.upsert_chunks(1, [chunk(1, "a.py", "alpha")])
        with self.assertRaises(VectorStoreError):
            VectorService(self.svc.store, HashingEmbedder(64)).ensure(1)


class FakeResp:
    def __init__(self, vecs):
        self.embeddings = [type("E", (), {"values": v})() for v in vecs]


class FakeGenai:
    def __init__(self, behaviours, dim=8):
        self.behaviours, self.calls, self.dim = list(behaviours), [], dim
        self.models = self

    def embed_content(self, model, contents, config):
        self.calls.append((model, list(contents), config))
        b = self.behaviours.pop(0) if self.behaviours else "ok"
        if isinstance(b, Exception):
            raise b
        return FakeResp([[1.0] * (b if isinstance(b, int) else self.dim) for _ in contents])


class RateLimit(Exception):
    code = 429


class AuthError(Exception):
    code = 401


class GeminiEmbedderTests(unittest.TestCase):
    def emb(self, client, **kw):
        self.sleeps = []
        return GeminiEmbedder(model="gemini-embedding-001", dimension=8, client=client, config_factory=lambda t: t,
                              sleep=self.sleeps.append, **kw)

    def test_batches_and_task_types_and_normalisation(self):
        c = FakeGenai([])
        e = self.emb(c, batch_size=2)
        vecs = e.embed_documents(["a", "b", "c", "d", "e"])
        self.assertEqual((len(vecs), [len(x[1]) for x in c.calls]), (5, [2, 2, 1]))
        self.assertTrue(all(x[2] == "RETRIEVAL_DOCUMENT" for x in c.calls))
        self.assertAlmostEqual(sum(x * x for x in vecs[0]), 1.0)
        e.embed_query("q")
        self.assertEqual(c.calls[-1][2], "RETRIEVAL_QUERY")

    def test_retries_rate_limits_with_backoff(self):
        c = FakeGenai([RateLimit("429 RESOURCE_EXHAUSTED"), RateLimit("429"), "ok"])
        out = self.emb(c).embed_documents(["a"])
        self.assertEqual((len(out), self.sleeps), (1, [1, 2]))

    def test_gives_up_after_max_retries(self):
        c = FakeGenai([RateLimit("429")] * 10)
        with self.assertRaises(EmbeddingError) as cm:
            self.emb(c, max_retries=2).embed_documents(["a"])
        self.assertTrue(cm.exception.retryable)
        self.assertEqual(len(c.calls), 3)

    def test_auth_errors_are_not_retried(self):
        c = FakeGenai([AuthError("bad key")])
        with self.assertRaises(EmbeddingError) as cm:
            self.emb(c).embed_documents(["a"])
        self.assertFalse(cm.exception.retryable)
        self.assertEqual((len(c.calls), self.sleeps), (1, []))

    def test_dimension_mismatch_detected(self):
        with self.assertRaises(EmbeddingError) as cm:
            self.emb(FakeGenai([5])).embed_documents(["a"])
        self.assertIn("dimension", str(cm.exception))

    def test_missing_key_without_client(self):
        with self.assertRaises(EmbeddingError):
            GeminiEmbedder(api_key="")

    def test_long_and_empty_text_are_clipped(self):
        c = FakeGenai([])
        self.emb(c).embed_documents(["x" * 50_000, ""])
        self.assertEqual((len(c.calls[0][1][0]), c.calls[0][1][1]), (8000, " "))


if __name__ == "__main__":
    unittest.main()
