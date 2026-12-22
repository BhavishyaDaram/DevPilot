"""RAG context retrieval for agents, always verified against live workspace files."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.rag.retriever import Retriever
from app.rag.verify import DELETED, INVALID, verify_chunks
from app.tools.base import ToolError
from app.tools.relevance import find_relevant_files
from app.tools.repository import read_file


@dataclass
class ContextItem:
    file_path: str
    start_line: int
    end_line: int
    text: str
    status: str  # fresh | moved | stale | keyword
    source: str  # rag | keyword
    score: float = 0.0

    @property
    def citation(self) -> str:
        return f"{self.file_path}:{self.start_line}-{self.end_line}"


class ContextProvider:
    """Repository-scoped RAG retrieval with a keyword-search fallback."""

    def __init__(self, retriever: Retriever | None, repo_id: int | None, repo_name: str = "", branch: str = ""):
        self.retriever = retriever
        self.repo_id = repo_id
        self.repo_name = repo_name
        self.branch = branch

    def retrieve(self, workspace: str | Path, title: str, body: str = "", top_k: int = 6) -> list:
        items: list[ContextItem] = []
        if self.retriever is not None and self.repo_id is not None:
            try:
                hits = self.retriever.retrieve(self.repo_id, title, body, branch=self.branch or None, top_k=top_k)
                for chunk in verify_chunks(workspace, hits, self.repo_name, self.branch):
                    if chunk.status not in (DELETED, INVALID) and chunk.current_text.strip():
                        items.append(
                            ContextItem(chunk.file_path, chunk.start_line, chunk.end_line, chunk.current_text, chunk.status, "rag", chunk.score)
                        )
            except Exception:
                items = []

        if not items:
            for match in find_relevant_files(workspace, title, body, max_results=top_k):
                try:
                    file_data = read_file(workspace, match["path"], max_bytes=4000)
                except ToolError:
                    continue
                items.append(
                    ContextItem(match["path"], 1, file_data["end_line"], file_data["content"], "keyword", "keyword", match["score"])
                )
        return items[:top_k]
