"""Repository-scoped vector search and heuristic reranking."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.rag.vector_service import VectorService
from app.tools.relevance import extract_terms

MAX_QUERY_CHARS = 2000


@dataclass
class RetrievedChunk:
    file_path: str
    start_line: int
    end_line: int
    score: float
    similarity: float
    text: str
    metadata: dict
    signals: dict = field(default_factory=dict)

    @property
    def citation(self) -> str:
        return f"{self.file_path}:{self.start_line}-{self.end_line}"


def build_query(issue_title: str, issue_body: str = "") -> str:
    body = re.sub(r"```.*?```", " ", issue_body or "", flags=re.S)[:1200]
    terms, mentions = extract_terms(f"{issue_title}\n{issue_body}")
    idents = [t for t, w in terms.items() if w >= 3][:15]
    query = " ".join(filter(None, [issue_title.strip(), body.strip(), " ".join(idents), " ".join(mentions[:5])]))
    return query[:MAX_QUERY_CHARS]


def _is_test_path(path: str) -> bool:
    low = path.lower()
    return "/tests/" in f"/{low}" or "/test_" in f"/{low}" or low.endswith(("_test.py", ".test.js", ".spec.ts", ".test.ts"))


class Retriever:
    def __init__(self, vectors: VectorService):
        self.vectors = vectors

    def search(
        self,
        repo_id: int,
        query: str,
        *,
        top_k: int = 8,
        branch: str | None = None,
        language: str | None = None,
        chunk_type: str | None = None,
        path_prefix: str | None = None,
    ) -> list:
        filters = {k: v for k, v in (("branch", branch), ("programming_language", language), ("chunk_type", chunk_type)) if v}
        hits = self.vectors.search(repo_id, query[:MAX_QUERY_CHARS], top_k=top_k * 3 if path_prefix else top_k, filters=filters)
        out = [self._wrap(h, h.score, {}) for h in hits if not path_prefix or h.metadata["file_path"].startswith(path_prefix)]
        return out[:top_k]

    @staticmethod
    def _wrap(hit, score: float, signals: dict) -> RetrievedChunk:
        meta = hit.metadata
        return RetrievedChunk(
            meta["file_path"],
            int(meta["start_line"]),
            int(meta["end_line"]),
            round(score, 4),
            round(hit.score, 4),
            hit.text,
            meta,
            signals,
        )

    def retrieve(
        self,
        repo_id: int,
        issue_title: str,
        issue_body: str = "",
        *,
        branch: str | None = None,
        top_k: int = 8,
        per_file_cap: int = 3,
    ) -> list:
        query = build_query(issue_title, issue_body)
        issue_lower = f"{issue_title}\n{issue_body}".lower()
        wants_tests = "test" in issue_lower
        terms, _ = extract_terms(f"{issue_title}\n{issue_body}")
        words = {t for t in terms if len(t) >= 4}
        filters = {"branch": branch} if branch else {}
        hits = self.vectors.search(repo_id, query, top_k=top_k * 4, filters=filters)

        ranked = []
        for hit in hits:
            meta, text_lower = hit.metadata, hit.text.lower()
            lexical = len([w for w in words if w in text_lower]) / max(len(words), 1)
            names = [n.lower() for n in (meta.get("function_name"), meta.get("class_name")) if n]
            name_hit = 1.0 if any(n in issue_lower for n in names) else 0.0
            path_hit = 1.0 if any(w in meta["file_path"].lower() for w in words) else 0.0
            test_penalty = 0.1 if (_is_test_path(meta["file_path"]) and not wants_tests) else 0.0
            score = hit.score + 0.15 * lexical + 0.25 * name_hit + 0.10 * path_hit - test_penalty
            signals = {
                "lexical": round(lexical, 3),
                "name_match": name_hit,
                "path_match": path_hit,
                "test_penalty": test_penalty,
            }
            ranked.append(self._wrap(hit, score, signals))

        ranked.sort(key=lambda r: (-r.score, r.file_path, r.start_line))
        out, per_file = [], {}
        for item in ranked:
            if per_file.get(item.file_path, 0) >= per_file_cap:
                continue
            per_file[item.file_path] = per_file.get(item.file_path, 0) + 1
            out.append(item)
            if len(out) == top_k:
                break
        return out
