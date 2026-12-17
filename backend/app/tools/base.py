"""Shared primitives for all DevPilot tools: error type, path safety, ignore rules.

Tools in this package are stdlib-only and take explicit parameters (no global
settings) so they stay easy to test and to call from LangGraph nodes.
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger("devpilot.tools")

IGNORED_DIRS = frozenset({
    ".git", "node_modules", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "dist", "build", ".idea", ".vscode", ".next",
})


class ToolError(Exception):
    """Expected, structured tool failure. `code` is machine-readable."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def is_ignored_dir(name: str) -> bool:
    return name in IGNORED_DIRS or name.endswith(".egg-info")


def resolve_in_workspace(root: str | Path, rel: str, *, allow_git: bool = False) -> Path:
    """Resolve `rel` under `root`, rejecting traversal, absolute paths and symlink escapes.

    The final path is fully resolved (symlinks followed) and must stay inside the
    resolved root. `.git` is off-limits unless explicitly allowed.
    """
    if not isinstance(rel, str):
        raise ToolError("invalid_path", "path must be a string")
    if "\x00" in rel:
        raise ToolError("invalid_path", "path contains a NUL byte")
    rel_path = Path(rel)
    if rel_path.is_absolute():
        raise ToolError("path_not_allowed", "absolute paths are not allowed")
    if ".." in rel_path.parts:
        raise ToolError("path_not_allowed", "'..' segments are not allowed")
    root_r = Path(root).resolve()
    target = (root_r / rel_path).resolve()
    if target != root_r and root_r not in target.parents:
        raise ToolError("path_escape", "path resolves outside the repository workspace")
    if not allow_git and ".git" in target.relative_to(root_r).parts:
        raise ToolError("path_not_allowed", ".git is not accessible")
    return target
