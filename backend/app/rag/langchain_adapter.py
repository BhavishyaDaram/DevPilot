"""LangChain view of the custom retriever, so DevPilot's repository-aware retrieval can be used in LangChain chains.
Imported lazily; NOT executed in the offline build environment (langchain-core not installed there)."""
from __future__ import annotations

from app.rag.retriever import Retriever


def make_langchain_retriever(retriever: Retriever, repo_id: int, branch: str | None = None, k: int = 6):
    from langchain_core.documents import Document
    from langchain_core.retrievers import BaseRetriever

    class DevPilotRetriever(BaseRetriever):
        def _get_relevant_documents(self, query: str, *, run_manager=None) -> list:   # noqa: ARG002
            hits = retriever.search(repo_id, query, top_k=k, branch=branch)
            return [Document(page_content=h.text, metadata={**h.metadata, "citation": h.citation, "score": h.score}) for h in hits]

    return DevPilotRetriever()
