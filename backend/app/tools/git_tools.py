"""Git tools. Never pushes to a default/protected branch; PR branches live under devpilot/."""
from __future__ import annotations

import base64
import re
import subprocess
from pathlib import Path

from app.tools.base import ToolError, logger, resolve_in_workspace
from app.tools.repository import _git

BRANCH_RE = re.compile(r"^devpilot/[a-z0-9][a-z0-9._/-]{0,80}$")
PROTECTED_BRANCHES = {"main", "master", "develop", "trunk", "production", "release"}
MAX_DIFF_CHARS = 200_000


def _check_branch(name: str) -> str:
    if (not BRANCH_RE.match(name or "") or ".." in name or name.endswith(("/", ".lock", "."))
            or "//" in name or name.rsplit("/", 1)[-1] in PROTECTED_BRANCHES):
        raise ToolError("invalid_branch", f"branch name {name!r} is not allowed (must look like devpilot/<slug>)")
    return name


def current_branch(ws) -> str:
    return _git(["rev-parse", "--abbrev-ref", "HEAD"], Path(ws), None, 30)


def branch_exists_local(ws, name: str) -> bool:
    proc = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "show-ref", "--verify", "--quiet", f"refs/heads/{name}"],
        cwd=Path(ws), capture_output=True, text=True, timeout=15,
    )
    return proc.returncode == 0


def branch_exists_remote(ws, name: str, token: str | None = None, remote: str = "origin", timeout: int = 30) -> bool:
    env = None
    if token:
        creds = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
               "GIT_CONFIG_VALUE_0": f"Authorization: basic {creds}"}
    try:
        out = _git(["ls-remote", "--heads", remote, name], Path(ws), env, timeout, scrub=token)
        return bool(out.strip())
    except ToolError:
        return False


def create_branch(ws, name: str) -> dict:
    _check_branch(name)
    if branch_exists_local(ws, name):
        if current_branch(ws) != name:
            _git(["checkout", "-q", name], Path(ws), None, 30)
        logger.info("create_branch %s (reused existing local branch)", name)
        return {"branch": name, "created": False}
    _git(["checkout", "-q", "-b", name], Path(ws), None, 30)
    logger.info("create_branch %s", name)
    return {"branch": name, "created": True}


def get_git_diff(ws, max_chars: int = MAX_DIFF_CHARS) -> dict:
    """Diff of the working tree vs HEAD, including new files (intent-to-add; nothing is committed)."""
    ws = Path(ws)
    _git(["add", "-N", "--", "."], ws, None, 60)
    names = _git(["diff", "HEAD", "--name-status"], ws, None, 60)
    stats = _git(["diff", "HEAD", "--numstat"], ws, None, 60)
    diff = _git(["diff", "HEAD", "--no-color"], ws, None, 60)
    adds = {}
    for line in stats.splitlines():
        a, d, p = line.split("\t", 2)
        adds[p] = (int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0)
    files = []
    for line in names.splitlines():
        status, path = line.split("\t", 1)[0][0], line.split("\t")[-1]
        files.append({"path": path, "status": {"A": "added", "M": "modified", "D": "deleted"}.get(status, status),
                      "additions": adds.get(path, (0, 0))[0], "deletions": adds.get(path, (0, 0))[1]})
    truncated = len(diff) > max_chars
    return {"diff": diff[:max_chars], "files": files, "truncated": truncated,
            "changed_lines": sum(f["additions"] + f["deletions"] for f in files)}


def stage_changes(ws, paths: list) -> dict:
    ws = Path(ws)
    safe = [resolve_in_workspace(ws, p).relative_to(ws.resolve()).as_posix() for p in paths]
    if not safe:
        raise ToolError("nothing_to_stage", "no paths given")
    _git(["add", "-A", "--", *safe], ws, None, 60)
    return {"staged": safe}


def commit_changes(ws, message: str, author_name: str = "DevPilot", author_email: str = "devpilot@users.noreply.github.com") -> dict:
    ws = Path(ws)
    if not _git(["diff", "--cached", "--name-only"], ws, None, 30):
        raise ToolError("nothing_to_commit", "no staged changes")
    _git(["-c", f"user.name={author_name}", "-c", f"user.email={author_email}", "commit", "-q", "--no-verify", "-m", message[:2000]], ws, None, 60)
    return {"sha": _git(["rev-parse", "HEAD"], ws, None, 30)}


def inspect_commit(ws, ref: str = "HEAD") -> dict:
    ws = Path(ws)
    if not re.fullmatch(r"[A-Za-z0-9_./-]{1,100}", ref) or ref.startswith("-"):
        raise ToolError("invalid_ref", "invalid ref")
    return {"sha": _git(["rev-parse", ref], ws, None, 30),
            "message": _git(["log", "-1", "--format=%B", ref], ws, None, 30),
            "files": _git(["show", "--name-only", "--format=", ref], ws, None, 30).splitlines()}


def push_branch(ws, branch: str, token: str | None = None, remote: str = "origin", timeout: int = 120) -> dict:
    """Push a devpilot/* branch. The token travels via git env config (not argv, not .git/config)."""
    _check_branch(branch)
    env = None
    if token:
        creds = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
               "GIT_CONFIG_VALUE_0": f"Authorization: basic {creds}"}
    logger.info("push_branch %s", branch)
    try:
        _git(["push", "--", remote, f"{branch}:refs/heads/{branch}"], Path(ws), env, timeout, scrub=token)
    except ToolError as exc:
        raise ToolError("push_failed", exc.message)
    return {"pushed": branch}
