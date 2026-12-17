"""Incremental repository indexer: detects added / modified / deleted files and only re-embeds what changed."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.database.base import MetadataStore
from app.rag.chunking import chunk_file
from app.rag.embeddings import EmbeddingError
from app.rag.ingest import scan_repository
from app.rag.secret_filter import contains_secret
from app.rag.vector_service import VectorService
from app.tools.base import logger

GROUP_CHUNKS = 200   # files are embedded and committed in groups so a failure keeps earlier progress


@dataclass
class IndexReport:
    status: str = "ready"            # ready | partial | failed
    added: list = field(default_factory=list)
    modified: list = field(default_factory=list)
    deleted: list = field(default_factory=list)
    unchanged: int = 0
    chunks_upserted: int = 0
    secret_chunks_dropped: int = 0
    skipped: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class RepositoryIndexer:
    def __init__(self, vectors: VectorService, store: MetadataStore):
        self.vectors, self.store = vectors, store

    def reset(self, repo_id: int) -> None:
        """Drop all vectors and bookkeeping (required after changing the embedding model)."""
        self.vectors.drop_repository(repo_id)
        self.store.clear_indexed_files(repo_id)

    def index(self, repo_id: int, repo_name: str, branch: str, root: str | Path, commit_sha: str = "") -> IndexReport:
        rep = IndexReport()
        model = self.vectors.embedder.model_name
        self.store.set_index_status(repo_id, branch, "indexing", commit_sha=commit_sha, embedding_model=model)
        try:
            self.vectors.ensure(repo_id)
            scan = scan_repository(root)
            rep.skipped = {k: len(v) for k, v in scan.skipped.items()}
            known = self.store.get_indexed_files(repo_id, branch)
            rep.deleted = sorted(set(known) - set(scan.files))
            rep.added = sorted(set(scan.files) - set(known))
            rep.modified = sorted(p for p in scan.files if p in known and known[p] != scan.files[p]["file_hash"])
            rep.unchanged = len(scan.files) - len(rep.added) - len(rep.modified)

            for path in rep.deleted:
                self.vectors.delete_file(repo_id, branch, path)
                self.store.remove_indexed_file(repo_id, branch, path)
            todo = []
            for path in rep.added + rep.modified:
                chunks = chunk_file(repo_id, repo_name, branch, path, scan.files[path]["text"])
                kept = [c for c in chunks if not contains_secret(c.text)]
                rep.secret_chunks_dropped += len(chunks) - len(kept)
                todo.append((path, kept))
            group, size = [], 0
            for item in todo:
                group.append(item)
                size += len(item[1])
                if size >= GROUP_CHUNKS:
                    self._commit_group(repo_id, branch, group, scan, rep)
                    group, size = [], 0
            if group:
                self._commit_group(repo_id, branch, group, scan, rep)
        except EmbeddingError as exc:
            rep.status = "partial" if exc.retryable else "failed"
            rep.errors.append(str(exc))
        except Exception as exc:
            rep.status = "failed"
            rep.errors.append(f"{type(exc).__name__}: {exc}")
            logger.error("indexing failed for repo %s: %s", repo_id, exc)
        files_now = len(self.store.get_indexed_files(repo_id, branch))
        info = self.vectors.stats(repo_id) or {}
        self.store.set_index_status(repo_id, branch, rep.status, commit_sha=commit_sha, files_indexed=files_now,
                                    chunks=info.get("count", 0), embedding_model=model, error="; ".join(rep.errors))
        return rep

    def _commit_group(self, repo_id, branch, group, scan, rep: IndexReport) -> None:
        all_chunks = [c for _, chunks in group for c in chunks]
        vectors = self.vectors.embedder.embed_documents([c.text for c in all_chunks]) if all_chunks else []   # may raise: nothing written
        it = iter(vectors)
        for path, chunks in group:
            self.vectors.store.delete_where(repo_id, {"branch": branch, "file_path": path})
            if chunks:
                self.vectors.store.upsert(repo_id, [c.id for c in chunks], [c.text for c in chunks],
                                          [next(it) for _ in chunks], [c.metadata for c in chunks])
            self.store.set_indexed_file(repo_id, branch, path, scan.files[path]["file_hash"], len(chunks))
            rep.chunks_upserted += len(chunks)
