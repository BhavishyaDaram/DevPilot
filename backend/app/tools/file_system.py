"""Safe file operations inside the workspace with protected-path checks and atomic rollback."""
from __future__ import annotations

import fnmatch
import os
from pathlib import Path

from app.tools.base import ToolError, logger, resolve_in_workspace

MAX_FILE_BYTES = 200_000
PROTECTED_GLOBS = [".github/*", ".env", ".env.*", "*.pem", "*.key", "id_rsa*", ".gitmodules", ".gitattributes"]


def is_protected(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(rel.rsplit("/", 1)[-1], g) for g in PROTECTED_GLOBS)


def _target(root, path: str) -> Path:
    if is_protected(path):
        raise ToolError("protected_path", f"{path} is protected and cannot be modified")
    if os.path.islink(Path(root) / path):
        raise ToolError("path_not_allowed", f"{path} is a symlink")
    return resolve_in_workspace(root, path)


def _check_text(content: str, path: str) -> bytes:
    if "\x00" in content:
        raise ToolError("invalid_content", f"{path}: binary content is not allowed")
    data = content.encode("utf-8")
    if len(data) > MAX_FILE_BYTES:
        raise ToolError("file_too_large", f"{path}: exceeds {MAX_FILE_BYTES} bytes")
    return data


def create_file(root, path: str, content: str) -> dict:
    target = _target(root, path)
    if target.exists():
        raise ToolError("already_exists", f"{path} already exists; use edit_file")
    data = _check_text(content, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    logger.info("create_file %s (%d bytes)", path, len(data))
    return {"path": path, "op": "create", "bytes": len(data)}


def edit_file(root, path: str, old_str: str, new_str: str) -> dict:
    """Replace a single exact occurrence of old_str in path."""
    target = _target(root, path)
    if not target.is_file():
        raise ToolError("not_found", f"{path} does not exist")
    if not old_str:
        raise ToolError("invalid_edit", "old_str must not be empty")
    text = target.read_text(encoding="utf-8")
    matches = text.count(old_str)
    if matches != 1:
        raise ToolError("edit_mismatch", f"{path}: old_str matched {matches} times (must match exactly once)")
    data = _check_text(text.replace(old_str, new_str), path)
    target.write_bytes(data)
    logger.info("edit_file %s", path)
    return {"path": path, "op": "edit", "bytes": len(data)}


def delete_file(root, path: str) -> dict:
    target = _target(root, path)
    if not target.is_file():
        raise ToolError("not_found", f"{path} is not a file")
    target.unlink()
    logger.info("delete_file %s", path)
    return {"path": path, "op": "delete", "bytes": 0}


def apply_edits(root, edits: list) -> list:
    """Apply a batch of edits atomically, rolling back all touched files on failure."""
    root = Path(root).resolve()
    snapshot: dict[str, bytes | None] = {}

    def remember(path: str) -> None:
        target = resolve_in_workspace(root, path)
        snapshot.setdefault(path, target.read_bytes() if target.is_file() else None)

    applied = []
    try:
        for edit in edits:
            remember(edit["path"])
            op = edit["op"]
            if op == "create":
                applied.append(create_file(root, edit["path"], edit["content"]))
            elif op == "edit":
                applied.append(edit_file(root, edit["path"], edit["old_str"], edit["new_str"]))
            elif op == "delete":
                applied.append(delete_file(root, edit["path"]))
            else:
                raise ToolError("invalid_edit", f"unknown op {op!r}")
        return applied
    except Exception:
        for path, original in snapshot.items():
            target = resolve_in_workspace(root, path)
            if original is None:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(original)
        raise
