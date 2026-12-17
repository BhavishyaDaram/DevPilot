"""Vector database service: the only object the rest of DevPilot uses to touch embeddings.

Responsibilities: collections per repository, embedding + storing chunks, semantic search with
metadata filters, update/delete of outdated embeddings, and hard repository isolation."""
from __future__ import annotations

from app.rag.embeddings import Embedder
from app.rag.models import Chunk, IsolationError, SearchHit
from app.rag.vector_store import VectorStore
from app.tools.base import logger


class VectorService:
    def __init__(self, store: VectorStore, embedder: Embedder):
        self.store, self.embedder = store, embedder

    def ensure(self, repo_id: int) -> None:
        self.store.ensure_collection(repo_id, self.embedder.model_name, self.embedder.dimension)

    def upsert_chunks(self, repo_id: int, chunks: list) -> int:
        """Embed first, then write: an embedding failure leaves the collection untouched."""
        self.ensure(repo_id)
        if not chunks:
            return 0
        for c in chunks:
            if c.metadata.get("repository_id") != repo_id:
                raise IsolationError(f"chunk {c.id} is tagged for repository {c.metadata.get('repository_id')}, not {repo_id}")
        vectors = self.embedder.embed_documents([c.text for c in chunks])
        self.store.upsert(repo_id, [c.id for c in chunks], [c.text for c in chunks], vectors, [c.metadata for c in chunks])
        return len(chunks)

    def delete_file(self, repo_id: int, branch: str, file_path: str) -> None:
        self.ensure(repo_id)
        self.store.delete_where(repo_id, {"branch": branch, "file_path": file_path})

    def delete_ids(self, repo_id: int, ids: list) -> None:
        self.store.delete_ids(repo_id, ids)

    def search(self, repo_id: int, query: str, top_k: int = 10, filters: dict | None = None) -> list:
        self.ensure(repo_id)
        where = {**(filters or {}), "repository_id": repo_id}   # always scoped, caller cannot override
        hits = self.store.query(repo_id, self.embedder.embed_query(query), top_k, where)
        safe = [h for h in hits if h.metadata.get("repository_id") == repo_id]
        if len(safe) != len(hits):
            logger.error("isolation violation: dropped %d foreign hits for repo %s", len(hits) - len(safe), repo_id)
            raise IsolationError("vector store returned results from another repository")
        return safe

    def stats(self, repo_id: int) -> dict | None:
        return self.store.collection_info(repo_id)

    def drop_repository(self, repo_id: int) -> None:
        self.store.delete_collection(repo_id)
