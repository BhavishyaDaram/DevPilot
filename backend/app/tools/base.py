"""Shared tool utilities: structured error class, ignore rules, and workspace path validation."""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger("devpilot.tools")

IGNORED_DIRS = frozenset({
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "dist", "build", ".idea", ".vscode", ".next",
})


class ToolError(Exception):
    """Structured tool failure carrying a machine-readable error code."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def is_ignored_dir(name: str) -> bool:
    return name in IGNORED_DIRS or name.endswith(".egg-info")


def resolve_in_workspace(root: str | Path, rel: str, *, allow_git: bool = False) -> Path:
    """Resolve rel under root while blocking path traversal, symlinks escaping root, and .git access."""
    if not isinstance(rel, str):
        raise ToolError("invalid_path", "path must be a string")
    if "\x00" in rel:
        raise ToolError("invalid_path", "path contains a NUL byte")
    rel_path = Path(rel)
    if rel_path.is_absolute():
        raise ToolError("path_not_allowed", "absolute paths are not allowed")
    if ".." in rel_path.parts:
        raise ToolError("path_not_allowed", "'..' segments are not allowed")
    root_resolved = Path(root).resolve()
    target = (root_resolved / rel_path).resolve()
    if target != root_resolved and root_resolved not in target.parents:
        raise ToolError("path_escape", "path resolves outside the repository workspace")
    if not allow_git and ".git" in target.relative_to(root_resolved).parts:
        raise ToolError("path_not_allowed", ".git is not accessible")
    return target
