"""The repository is the source of truth. Retrieved chunks are only POINTERS; before any agent edits a
file, its latest actual content is read from the workspace. Outdated indexed text is never passed on."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.rag.chunking import chunk_file, content_hash
from app.tools.base import ToolError, resolve_in_workspace

FRESH, MOVED, STALE, DELETED, INVALID = "fresh", "moved", "stale", "deleted", "invalid"


@dataclass
class VerifiedChunk:
    file_path: str
    start_line: int
    end_line: int
    status: str
    current_text: str          # ALWAYS from the live workspace (empty if deleted/invalid)
    score: float = 0.0

    @property
    def citation(self) -> str:
        return f"{self.file_path}:{self.start_line}-{self.end_line}"


def _read(workspace, path):
    try:
        t = resolve_in_workspace(workspace, path)
        if not t.is_file():
            return None
        data = t.read_bytes()
        return None if b"\x00" in data[:8000] else data.decode("utf-8", errors="replace")
    except (ToolError, OSError):
        return None


def verify_chunks(workspace: str | Path, chunks: list, repo_name: str = "", branch: str = "") -> list:
    out = []
    for c in chunks:
        try:
            resolve_in_workspace(workspace, c.file_path)
        except ToolError:
            out.append(VerifiedChunk(c.file_path, c.start_line, c.end_line, INVALID, "", c.score))
            continue
        text = _read(workspace, c.file_path)
        if text is None:
            out.append(VerifiedChunk(c.file_path, c.start_line, c.end_line, DELETED, "", c.score))
            continue
        lines = text.splitlines()
        span = "\n".join(lines[c.start_line - 1:c.end_line])
        if content_hash(span) == c.metadata.get("content_hash"):
            out.append(VerifiedChunk(c.file_path, c.start_line, c.end_line, FRESH, span, c.score))
            continue
        fresh = chunk_file(int(c.metadata.get("repository_id", 0)), repo_name, branch, c.file_path, text)
        m = c.metadata
        same_hash = next((f for f in fresh if f.metadata["content_hash"] == m.get("content_hash")), None)
        same_name = next((f for f in fresh if (m.get("function_name") or m.get("class_name"))
                          and f.metadata["function_name"] == m.get("function_name") and f.metadata["class_name"] == m.get("class_name")
                          and f.metadata["chunk_type"] == m.get("chunk_type")), None)
        found = same_hash or same_name
        if found:
            fm = found.metadata
            out.append(VerifiedChunk(c.file_path, fm["start_line"], fm["end_line"], MOVED, found.text, c.score))
        else:
            out.append(VerifiedChunk(c.file_path, c.start_line, c.end_line, STALE, span, c.score))
    return out


def read_current_files(workspace: str | Path, paths: list, max_chars: int = 12_000) -> dict:
    """Latest on-disk contents (what the Coder must base edits on). Missing/unsafe paths are omitted."""
    result = {}
    for p in dict.fromkeys(paths):
        text = _read(workspace, p)
        if text is not None:
            result[p] = text[:max_chars]
    return result
