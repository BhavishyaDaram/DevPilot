"""TEST DOUBLE ONLY. Same contract as PgVectorStore, pure Python, optional JSON persistence.
Used by unit tests so the RAG pipeline is verifiable where no PostgreSQL/pgvector server is available. The shared
contract tests in tests/test_rag_vector.py also run against the real PgVectorStore when
DEVPILOT_TEST_DATABASE_URL is set."""
from __future__ import annotations

import json
import math
from pathlib import Path

from app.rag.models import SearchHit, VectorStoreError


class InMemoryVectorStore:
    def __init__(self, path=None):
        self._path = Path(path) if path else None
        self._data: dict = {}
        if self._path and self._path.exists():
            self._data = {int(k): v for k, v in json.loads(self._path.read_text()).items()}

    def _save(self):
        if self._path:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(self._data))

    def _c(self, repo_id):
        if repo_id not in self._data:
            raise VectorStoreError(f"collection for repository {repo_id} does not exist")
        return self._data[repo_id]

    def ensure_collection(self, repo_id, embedding_model, dimension):
        c = self._data.setdefault(repo_id, {"model": embedding_model, "dim": dimension, "items": {}})
        if c["model"] != embedding_model or c["dim"] != dimension:
            raise VectorStoreError("embedding model/dimension mismatch; re-index required")
        self._save()

    def upsert(self, repo_id, ids, documents, embeddings, metadatas):
        c = self._c(repo_id)
        for i, d, e, m in zip(ids, documents, embeddings, metadatas):
            if len(e) != c["dim"]:
                raise VectorStoreError(f"embedding has {len(e)} dims, collection expects {c['dim']}")
            c["items"][i] = {"doc": d, "emb": list(e), "meta": {k: ("" if v is None else v) for k, v in m.items()}}
        self._save()

    @staticmethod
    def _match(meta, where):
        return all(meta.get(k) == v for k, v in (where or {}).items())

    def query(self, repo_id, embedding, top_k, where=None):
        c = self._c(repo_id)
        hits = []
        for i, it in c["items"].items():
            if self._match(it["meta"], where):
                dot = sum(a * b for a, b in zip(embedding, it["emb"]))
                na, nb = math.sqrt(sum(a * a for a in embedding)), math.sqrt(sum(b * b for b in it["emb"]))
                hits.append(SearchHit(i, it["doc"], dict(it["meta"]), 1.0 - (dot / (na * nb) if na and nb else 0.0)))
        return sorted(hits, key=lambda h: (h.distance, h.id))[:top_k]

    def delete_ids(self, repo_id, ids):
        c = self._c(repo_id)
        for i in ids:
            c["items"].pop(i, None)
        self._save()

    def delete_where(self, repo_id, where):
        c = self._c(repo_id)
        c["items"] = {i: it for i, it in c["items"].items() if not self._match(it["meta"], where)}
        self._save()

    def count(self, repo_id):
        return len(self._c(repo_id)["items"])

    def collection_info(self, repo_id):
        c = self._data.get(repo_id)
        return None if c is None else {"embedding_model": c["model"], "dimension": c["dim"], "count": len(c["items"])}

    def delete_collection(self, repo_id):
        self._data.pop(repo_id, None)
        self._save()

    def list_repository_ids(self):
        return sorted(self._data)
