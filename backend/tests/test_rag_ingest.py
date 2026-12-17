import os
import tempfile
import unittest
from pathlib import Path

from app.database.sqlite_testing import SqliteMetadataStore as MetadataStore
from app.rag.chunking import chunk_file, language_for
from app.rag.embeddings import EmbeddingError, HashingEmbedder
from app.rag.indexer import RepositoryIndexer
from app.rag.ingest import scan_repository
from app.rag.models import VectorStoreError
from app.rag.secret_filter import contains_secret, is_secret_path
from app.rag.testing import InMemoryVectorStore
from app.rag.vector_service import VectorService
from tests.helpers import write

PY = '''import os

LIMIT = 10


def small(a):
    """tiny"""
    return a + 1


@decorator
async def fetch(url):
    return url


class Tiny:
    x = 1

    def m(self):
        return 2
'''


def reconstruct(text, chunk):
    m = chunk.metadata
    return "\n".join(text.splitlines()[m["start_line"] - 1:m["end_line"]])


class ChunkingTests(unittest.TestCase):
    def chunks(self, path, text):
        return chunk_file(1, "repo", "main", path, text)

    def test_python_boundaries_names_and_exact_lines(self):
        cs = self.chunks("a.py", PY)
        by = {(c.metadata["chunk_type"], c.metadata["function_name"], c.metadata["class_name"]): c for c in cs}
        self.assertEqual(set(by), {("module", "", ""), ("function", "small", ""), ("function", "fetch", ""), ("class", "", "Tiny")})
        for c in cs:
            self.assertEqual(c.text, reconstruct(PY, c))               # line numbers point at the real text
        self.assertTrue(by[("function", "fetch", "")].text.startswith("@decorator"))   # decorators included
        self.assertEqual(by[("function", "small", "")].metadata["start_line"], 6)
        self.assertIn("def m(self)", by[("class", "", "Tiny")].text)   # small class stays whole

    def test_small_functions_are_not_split(self):
        cs = self.chunks("a.py", "def f():\n" + "    x = 1\n" * 100)
        self.assertEqual(len(cs), 1)

    def test_large_class_splits_into_header_and_methods(self):
        body = "".join(f"    def m{i}(self):\n        return {i}\n\n" for i in range(40))
        cs = self.chunks("big.py", f"class Big:\n    '''doc'''\n\n{body}")
        kinds = [(c.metadata["chunk_type"], c.metadata["function_name"]) for c in cs]
        self.assertEqual(kinds[0], ("class", ""))
        self.assertIn(("method", "m39"), kinds)
        self.assertTrue(all(c.metadata["class_name"] == "Big" for c in cs))

    def test_huge_function_is_windowed_with_overlap(self):
        cs = self.chunks("h.py", "def huge():\n" + "    x = 1\n" * 300)
        self.assertGreater(len(cs), 2)
        self.assertTrue(all(c.metadata["function_name"] == "huge" for c in cs))
        self.assertTrue(all(c.metadata["end_line"] - c.metadata["start_line"] < 125 for c in cs))
        self.assertLess(cs[1].metadata["start_line"], cs[0].metadata["end_line"])

    def test_syntax_error_falls_back_to_windows(self):
        cs = self.chunks("bad.py", "def broken(:\n    pass\n")
        self.assertEqual([c.metadata["chunk_type"] for c in cs], ["code"])

    def test_markdown_by_heading(self):
        cs = self.chunks("README.md", "# Title\nintro\n\n## Usage\nrun it\n")
        self.assertEqual([c.metadata["chunk_type"] for c in cs], ["doc", "doc"])
        self.assertEqual([c.metadata["start_line"] for c in cs], [1, 4])

    def test_dedup_and_stable_ids(self):
        text = "def f():\n    return 1\n\n\ndef g():\n    return 1\n"
        self.assertEqual(len(self.chunks("a.py", text)), 2)             # f and g differ by name
        dup = "x = 1\n\n\ndef a():\n    pass\n\n\ndef a():\n    pass\n"
        cs = self.chunks("d.py", dup)
        self.assertEqual(len([c for c in cs if c.metadata["function_name"] == "a"]), 1)
        self.assertEqual([c.id for c in cs], [c.id for c in self.chunks("d.py", dup)])
        self.assertNotEqual(self.chunks("a.py", text)[0].id, chunk_file(2, "r", "main", "a.py", text)[0].id)

    def test_generic_language_windows_and_metadata_fields(self):
        cs = self.chunks("m.go", "package main\n" + "// line\n" * 200)
        self.assertGreater(len(cs), 2)
        required = {"repository_id", "repository_name", "branch", "file_path", "programming_language", "chunk_type",
                    "function_name", "class_name", "start_line", "end_line", "content_hash"}
        self.assertTrue(required <= set(cs[0].metadata))
        self.assertEqual(language_for("x.PY"), "python")
        self.assertEqual(self.chunks("e.py", "\n\n   \n"), [])


class SecretAndScanTests(unittest.TestCase):
    def test_secret_detection(self):
        for t in ["ghp_" + "a" * 36, "AKIA" + "A" * 16, "-----BEGIN RSA PRIVATE KEY-----", 'api_key = "abcdefghijklmnop1234"']:
            self.assertTrue(contains_secret(t), t)
        self.assertFalse(contains_secret("def total(prices):\n    return sum(prices)"))
        for p in [".env", "config/.env.local", "certs/server.pem", "my_secrets.py", "id_rsa", ".aws/credentials"]:
            self.assertTrue(is_secret_path(p), p)
        self.assertFalse(is_secret_path("app/validators.py"))

    def test_scan_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            write(r, "app/ok.py", "def a():\n    return 1\n")
            write(r, "README.md", "# hi\n")
            write(r, "node_modules/x/index.js", "x")
            write(r, "vendor/lib.py", "x = 1")
            write(r, ".env", "TOKEN=abc")
            write(r, "assets/logo.png", b"\x89PNG\x00\x01")
            write(r, "data.py", b"\x00binary\x00")
            write(r, "package-lock.json", "{}")
            write(r, "gen.py", "# Code generated by tool. DO NOT EDIT.\nx = 1\n")
            write(r, "big.py", "x = 1\n" * 100_000)
            write(r, "notes.xyz", "unsupported")
            os.symlink("/etc/hostname", r / "link.py")
            s = scan_repository(r)
            self.assertEqual(set(s.files), {"app/ok.py", "README.md"})
            self.assertEqual({k: sorted(v) for k, v in s.skipped.items() if k != "unsupported_type"}, {
                "dependency_or_build_dir": ["vendor/lib.py"], "secret_file": [".env"], "lock_or_generated": ["package-lock.json"],
                "binary": ["data.py"], "generated": ["gen.py"], "too_large": ["big.py"]})


class CountingEmbedder(HashingEmbedder):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.embedded = []
        self.fail_after = None

    def embed_documents(self, texts):
        if self.fail_after is not None and len(self.embedded) >= self.fail_after:
            raise EmbeddingError("rate limited", True)
        self.embedded += texts
        return super().embed_documents(texts)


class IndexerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = Path(self.tmp.name)
        self.repo = self.t / "repo"
        write(self.repo, "app/validators.py", "def validate_email(email):\n    return '@' in email\n")
        write(self.repo, "app/billing.py", "def compute_tax(amount):\n    return amount * 0.08\n")
        write(self.repo, "README.md", "# Demo\nA tiny shop.\n")
        write(self.repo, ".env", "GEMINI_API_KEY=abcdefghijklmnopqrstuvwxyz")
        self.open()
        self.rid = self.store.add_repository("o", "demo", "main")

    def open(self, embedder=None):
        self.store = MetadataStore(self.t / "m.sqlite3")
        self.emb = embedder or CountingEmbedder(128)
        self.vectors = VectorService(InMemoryVectorStore(self.t / "v.json"), self.emb)
        self.indexer = RepositoryIndexer(self.vectors, self.store)

    def run_index(self):
        return self.indexer.index(self.rid, "demo", "main", self.repo, "sha1")

    def paths(self, q="email tax demo"):
        return {h.metadata["file_path"] for h in self.vectors.search(self.rid, q, top_k=20)}

    def test_first_index(self):
        r = self.run_index()
        self.assertEqual((r.status, r.added, r.unchanged, r.skipped), ("ready", ["README.md", "app/billing.py", "app/validators.py"], 0, {"secret_file": 1}))
        self.assertEqual(self.paths(), {"README.md", "app/billing.py", "app/validators.py"})
        st = self.store.get_index_status(self.rid)
        self.assertEqual((st["status"], st["files_indexed"], st["commit_sha"]), ("ready", 3, "sha1"))
        self.assertGreaterEqual(st["chunks"], 3)
        self.assertFalse(any("GEMINI" in t for t in self.emb.embedded))   # secrets never reach the embedder

    def test_second_run_is_a_noop(self):
        self.run_index()
        before = len(self.emb.embedded)
        r = self.run_index()
        self.assertEqual((r.added, r.modified, r.deleted, r.unchanged, r.chunks_upserted), ([], [], [], 3, 0))
        self.assertEqual(len(self.emb.embedded), before)                 # nothing re-embedded

    def test_modified_file_replaces_old_chunks_only_for_that_file(self):
        self.run_index()
        before = len(self.emb.embedded)
        write(self.repo, "app/validators.py", "def check_address(value):\n    return bool(value)\n")
        r = self.run_index()
        self.assertEqual((r.modified, r.added, r.deleted), (["app/validators.py"], [], []))
        self.assertEqual(len(self.emb.embedded) - before, 1)
        texts = {h.text for h in self.vectors.search(self.rid, "email address", top_k=20)}
        self.assertTrue(any("check_address" in t for t in texts))
        self.assertFalse(any("validate_email" in t for t in texts))       # outdated embedding deleted

    def test_deleted_and_added_files(self):
        self.run_index()
        (self.repo / "app/billing.py").unlink()
        write(self.repo, "app/shipping.py", "def shipping_cost(w):\n    return 5\n")
        r = self.run_index()
        self.assertEqual((r.deleted, r.added), (["app/billing.py"], ["app/shipping.py"]))
        self.assertEqual(self.paths("tax shipping"), {"README.md", "app/validators.py", "app/shipping.py"})
        self.assertEqual(set(self.store.get_indexed_files(self.rid, "main")), {"README.md", "app/validators.py", "app/shipping.py"})

    def test_chunks_with_secrets_are_dropped(self):
        write(self.repo, "app/conf.py", 'TOKEN = "ghp_' + "a" * 36 + '"\n\n\ndef safe():\n    return 1\n')
        r = self.run_index()
        self.assertGreaterEqual(r.secret_chunks_dropped, 1)
        self.assertFalse(any("ghp_" in h.text for h in self.vectors.search(self.rid, "token", top_k=50)))

    def test_persistence_across_restart_stays_incremental(self):
        self.run_index()
        self.open()                                                      # brand new service objects, same files
        r = self.run_index()
        self.assertEqual((r.unchanged, r.chunks_upserted, len(self.emb.embedded)), (3, 0, 0))
        self.assertTrue(self.vectors.search(self.rid, "email"))

    def test_rate_limit_keeps_progress_and_retry_finishes(self):
        for i in range(5):
            write(self.repo, f"m{i}.py", "def f%d():\n    return %d\n" % (i, i) + "\n".join(f"# {j}" for j in range(5)) * 1)
        from app.rag import indexer as ix
        old, ix.GROUP_CHUNKS = ix.GROUP_CHUNKS, 2
        self.addCleanup(setattr, ix, "GROUP_CHUNKS", old)
        self.emb.fail_after = 3
        r = self.run_index()
        self.assertEqual(r.status, "partial")
        done = set(self.store.get_indexed_files(self.rid, "main"))
        self.assertTrue(0 < len(done) < 8)
        self.assertEqual(self.store.get_index_status(self.rid)["status"], "partial")
        self.emb.fail_after = None
        r2 = self.run_index()
        self.assertEqual((r2.status, len(self.store.get_indexed_files(self.rid, "main"))), ("ready", 8))
        self.assertEqual(r2.unchanged, len(done))                        # earlier progress was kept

    def test_changing_embedding_model_requires_reset(self):
        self.run_index()
        self.open(CountingEmbedder(64))
        r = self.run_index()
        self.assertEqual(r.status, "failed")
        self.assertIn("re-index", r.errors[0])
        self.indexer.reset(self.rid)
        r = self.run_index()
        self.assertEqual((r.status, len(r.added)), ("ready", 3))

    def test_auth_failure_marks_failed_not_partial(self):
        class Bad(HashingEmbedder):
            def embed_documents(self, texts):
                raise EmbeddingError("invalid API key", False)
        self.open(Bad(128))
        self.assertEqual(self.run_index().status, "failed")

    def test_repositories_do_not_mix(self):
        self.run_index()
        rid2 = self.store.add_repository("o", "other", "main")
        other = self.t / "other"
        write(other, "app/validators.py", "def validate_email(email):\n    return 'OTHER REPO'\n")
        self.indexer.index(rid2, "other", "main", other)
        for rid, marker in ((self.rid, "OTHER REPO"), (rid2, "compute_tax")):
            texts = " ".join(h.text for h in self.vectors.search(rid, "validate email tax", top_k=50))
            self.assertNotIn(marker, texts)


if __name__ == "__main__":
    unittest.main()
