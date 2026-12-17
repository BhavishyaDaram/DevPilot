"""RAG context for agents. Retrieved chunks are POINTERS; the text agents see is re-read from the workspace."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.rag.retriever import Retriever
from app.rag.verify import DELETED, INVALID, verify_chunks
from app.tools.relevance import find_relevant_files
from app.tools.repository import read_file
from app.tools.base import ToolError


@dataclass
class ContextItem:
    file_path: str
    start_line: int
    end_line: int
    text: str            # current on-disk text
    status: str          # fresh | moved | stale | keyword
    source: str          # rag | keyword
    score: float = 0.0

    @property
    def citation(self) -> str:
        return f"{self.file_path}:{self.start_line}-{self.end_line}"


class ContextProvider:
    """Repository-scoped retrieval + verification, with a keyword fallback when nothing is indexed."""

    def __init__(self, retriever: Retriever | None, repo_id: int | None, repo_name: str = "", branch: str = ""):
        self.retriever, self.repo_id, self.repo_name, self.branch = retriever, repo_id, repo_name, branch

    def retrieve(self, workspace: str | Path, title: str, body: str = "", top_k: int = 6) -> list:
        items: list[ContextItem] = []
        if self.retriever is not None and self.repo_id is not None:
            try:
                hits = self.retriever.retrieve(self.repo_id, title, body, branch=self.branch or None, top_k=top_k)
                for v in verify_chunks(workspace, hits, self.repo_name, self.branch):
                    if v.status not in (DELETED, INVALID) and v.current_text.strip():
                        items.append(ContextItem(v.file_path, v.start_line, v.end_line, v.current_text, v.status, "rag", v.score))
            except Exception:  # retrieval problems must never block the run; fall back below
                items = []
        if not items:
            for r in find_relevant_files(workspace, title, body, max_results=top_k):
                try:
                    f = read_file(workspace, r["path"], max_bytes=4000)
                except ToolError:
                    continue
                items.append(ContextItem(r["path"], 1, f["end_line"], f["content"], "keyword", "keyword", r["score"]))
        return items[:top_k]
