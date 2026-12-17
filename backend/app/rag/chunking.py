"""Meaningful, line-accurate chunking that preserves function/class boundaries."""
from __future__ import annotations

import ast
import hashlib
import re
from pathlib import PurePosixPath

from app.rag.models import Chunk
from app.rag.treesitter import parse_definitions

MAX_CHUNK_LINES = 120
CLASS_WHOLE_MAX = 80          # classes up to this size stay in ONE chunk
WINDOW, OVERLAP = 100, 10
GENERIC_WINDOW = 60

LANG_BY_EXT = {".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".ts": "typescript",
               ".tsx": "tsx", ".java": "java", ".go": "go", ".rs": "rust", ".rb": "ruby", ".cs": "c_sharp",
               ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".hpp": "cpp", ".php": "php", ".kt": "kotlin", ".swift": "swift",
               ".md": "markdown", ".rst": "text", ".txt": "text",
               ".toml": "config", ".yaml": "config", ".yml": "config", ".json": "config", ".cfg": "config", ".ini": "config", ".sql": "sql", ".sh": "shell"}
DOC_LANGS = {"markdown", "text"}


def language_for(path: str) -> str | None:
    return LANG_BY_EXT.get(PurePosixPath(path).suffix.lower())


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _windows(start: int, end: int, size: int, overlap: int) -> list:
    if end - start + 1 <= size:
        return [(start, end)]
    out, s = [], start
    while s <= end:
        e = min(s + size - 1, end)
        out.append((s, e))
        if e == end:
            break
        s = e - overlap + 1
    return out


def _py_spans(source: str, lines: list):
    tree = ast.parse(source)
    spans, covered = [], set()

    def first_line(n):
        return min([n.lineno] + [d.lineno for d in getattr(n, "decorator_list", [])])

    def add(s, e, kind, fname="", cname=""):
        spans.append((s, e, kind, fname, cname))
        covered.update(range(s, e + 1))

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            add(first_line(node), node.end_lineno, "function", node.name)
        elif isinstance(node, ast.ClassDef):
            s, e = first_line(node), node.end_lineno
            methods = [b for b in node.body if isinstance(b, (ast.FunctionDef, ast.AsyncFunctionDef))]
            if e - s + 1 <= CLASS_WHOLE_MAX or not methods:
                add(s, e, "class", cname=node.name)
            else:
                add(s, first_line(methods[0]) - 1, "class", cname=node.name)
                for m in methods:
                    add(first_line(m), m.end_lineno, "method", m.name, node.name)
    run = []
    for i in range(1, len(lines) + 2):
        if i <= len(lines) and i not in covered:
            run.append(i)
        elif run:
            if any(lines[j - 1].strip() for j in run):
                spans.append((run[0], run[-1], "module", "", ""))
            run = []
    return spans


def _md_spans(lines: list):
    heads = [i + 1 for i, l in enumerate(lines) if re.match(r"#{1,6}\s", l)]
    bounds = ([1] if not heads or heads[0] != 1 else []) + heads + [len(lines) + 1]
    return [(a, b - 1, "doc", "", "") for a, b in zip(bounds, bounds[1:]) if b - 1 >= a]


def chunk_file(repo_id: int, repo_name: str, branch: str, path: str, text: str) -> list:
    lang = language_for(path) or "text"
    lines = text.splitlines()
    if not any(l.strip() for l in lines):
        return []
    spans = None
    if lang == "python":
        try:
            spans = _py_spans(text, lines)
        except SyntaxError:
            spans = None
    elif lang == "markdown":
        spans = _md_spans(lines)
    elif lang not in DOC_LANGS and lang != "config":
        defs = parse_definitions(lang, text)
        if defs:
            spans, covered = [(s, e, k, n if k != "class" else "", n if k == "class" else "") for s, e, k, n in defs], set()
            for s, e, *_ in spans:
                covered.update(range(s, e + 1))
            run = []
            for i in range(1, len(lines) + 2):
                if i <= len(lines) and i not in covered:
                    run.append(i)
                elif run:
                    if any(lines[j - 1].strip() for j in run):
                        spans.append((run[0], run[-1], "module", "", ""))
                    run = []
    kind_default = "doc" if lang in DOC_LANGS else ("config" if lang == "config" else "code")
    if spans is None:
        spans = [(1, len(lines), kind_default, "", "")]

    chunks, seen = [], set()
    for s, e, kind, fname, cname in sorted(spans):
        size, overlap = (GENERIC_WINDOW if kind == kind_default and lang != "markdown" else WINDOW), OVERLAP
        limit = GENERIC_WINDOW + 20 if kind == kind_default and lang != "markdown" else MAX_CHUNK_LINES
        for ws, we in (_windows(s, e, size, overlap) if e - s + 1 > limit else [(s, e)]):
            body = "\n".join(lines[ws - 1:we])
            if not body.strip():
                continue
            h = content_hash(body)
            cid = hashlib.sha1(f"{repo_id}|{path}|{h}".encode()).hexdigest()[:32]
            if cid in seen:          # identical text twice in one file -> stored once
                continue
            seen.add(cid)
            chunks.append(Chunk(cid, body, {
                "repository_id": repo_id, "repository_name": repo_name, "branch": branch, "file_path": path,
                "programming_language": lang, "chunk_type": kind, "function_name": fname, "class_name": cname,
                "start_line": ws, "end_line": we, "content_hash": h}))
    return chunks
