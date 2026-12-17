"""Repository tools: clone, inspect, list, read, search, detect project type.

All reads treat repository content as UNTRUSTED DATA. Nothing here executes
repository code; `suggested_test_command` is a suggestion for the (future)
Docker test runner and is never run on the host.
"""
from __future__ import annotations

import base64
import fnmatch
import json
import os
import re
import subprocess
import tomllib
from collections import Counter
from pathlib import Path

from app.tools.base import ToolError, is_ignored_dir, logger, resolve_in_workspace

GITHUB_URL_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_READ_FILE_BYTES = 2_000_000
MAX_SEARCH_FILE_BYTES = 1_000_000
LANG_BY_EXT = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".ts": "typescript",
    ".tsx": "typescript", ".java": "java", ".go": "go", ".rs": "rust", ".rb": "ruby",
    ".cs": "csharp", ".cpp": "cpp", ".c": "c", ".php": "php",
}


# ----------------------------------------------------------------- clone
def parse_github_url(url: str) -> tuple[str, str]:
    m = GITHUB_URL_RE.match(url or "")
    if not m:
        raise ToolError("invalid_url", "only https://github.com/<owner>/<repo> URLs are allowed")
    return m.group(1), m.group(2)


def _git(args: list[str], cwd: Path | None, env_extra: dict | None, timeout: int, scrub: str | None = None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true", **(env_extra or {})}
    try:
        proc = subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError:
        raise ToolError("git_unavailable", "git executable not found")
    except subprocess.TimeoutExpired:
        raise ToolError("timeout", f"git {args[0]} exceeded {timeout}s")
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        if scrub:
            err = err.replace(scrub, "***")
        raise ToolError("git_failed", f"git {args[0]} failed: {err[:500]}")
    return proc.stdout.strip()


def clone_repository(
    url: str,
    workspace_root: str | Path,
    run_id: str,
    *,
    token: str | None = None,
    branch: str | None = None,
    allow_local: bool = False,
    timeout: int = 120,
) -> dict:
    """Clone into <workspace_root>/<run_id>/repo. Never overwrites an existing clone.

    Only https://github.com URLs are accepted (local paths only with allow_local=True,
    intended for tests). The token is passed through git's environment config, so it
    never appears in argv or in .git/config.
    """
    if not RUN_ID_RE.match(run_id or ""):
        raise ToolError("invalid_run_id", "run_id must match [A-Za-z0-9_-]{1,64}")
    if branch is not None:
        if not re.fullmatch(r"[A-Za-z0-9_./-]{1,120}", branch) or branch.startswith("-") or ".." in branch:
            raise ToolError("invalid_branch", "invalid base branch name")
    if url and Path(url).is_dir():
        if not allow_local:
            raise ToolError("invalid_url", "local paths are not allowed")
        source, depth = str(Path(url).resolve()), []
    else:
        parse_github_url(url)
        source = url
        depth = ["--depth", "1", "--no-tags", *(["--branch", branch] if branch else [])]

    run_dir = Path(workspace_root).resolve() / run_id
    dest = run_dir / "repo"
    if dest.exists():
        raise ToolError("already_exists", "workspace for this run already contains a clone")
    run_dir.mkdir(parents=True, exist_ok=True)

    env_extra = None
    if token:
        creds = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env_extra = {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
            "GIT_CONFIG_VALUE_0": f"Authorization: basic {creds}",
        }
    logger.info("clone_repository run_id=%s source=%s", run_id, url)
    try:
        _git(["clone", "--quiet", *depth, "--", source, str(dest)], None, env_extra, timeout, scrub=token)
        if branch and Path(url).is_dir():
            _git(["checkout", "-q", branch], dest, None, 30)
    except ToolError as exc:
        _remove_tree(run_dir)  # our own freshly created dir only
        raise ToolError("clone_failed", exc.message) if exc.code == "git_failed" else exc
    return {
        "path": str(dest),
        "head_commit": _git(["rev-parse", "HEAD"], dest, None, 30),
        "default_branch": _git(["rev-parse", "--abbrev-ref", "HEAD"], dest, None, 30),
    }


def _remove_tree(path: Path) -> None:
    import shutil
    shutil.rmtree(path, ignore_errors=True)


# ------------------------------------------------------------ filesystem
def _walk(start: Path):
    """Yield regular files; never follows or yields symlinks; skips ignored dirs."""
    for dirpath, dirnames, filenames in os.walk(start, followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames
            if not is_ignored_dir(d) and not os.path.islink(os.path.join(dirpath, d))
        )
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            if not os.path.islink(full):
                yield Path(full)


def list_files(root: str | Path, subdir: str = "", max_files: int = 2000) -> dict:
    root_r = Path(root).resolve()
    base = resolve_in_workspace(root_r, subdir) if subdir else root_r
    if not base.is_dir():
        raise ToolError("not_a_directory", f"{subdir or '.'} is not a directory")
    files, truncated = [], False
    for p in _walk(base):
        if len(files) >= max_files:
            truncated = True
            break
        files.append({"path": p.relative_to(root_r).as_posix(), "size": p.stat().st_size})
    return {"files": files, "truncated": truncated}


def _is_binary(data: bytes) -> bool:
    return b"\x00" in data[:8000]


def read_file(
    root: str | Path, path: str, *, start_line: int = 1, end_line: int | None = None,
    max_bytes: int = 100_000,
) -> dict:
    target = resolve_in_workspace(root, path)
    if not target.exists():
        raise ToolError("not_found", f"{path} does not exist")
    if not target.is_file():
        raise ToolError("not_a_file", f"{path} is not a regular file")
    if target.stat().st_size > MAX_READ_FILE_BYTES:
        raise ToolError("file_too_large", f"{path} exceeds {MAX_READ_FILE_BYTES} bytes")
    data = target.read_bytes()
    if _is_binary(data):
        raise ToolError("binary_file", f"{path} appears to be binary")
    lines = data.decode("utf-8", errors="replace").splitlines()
    if start_line < 1:
        raise ToolError("invalid_range", "start_line must be >= 1")
    end = len(lines) if end_line is None else min(end_line, len(lines))
    content = "\n".join(lines[start_line - 1:end])
    truncated = len(content.encode()) > max_bytes
    if truncated:
        content = content.encode()[:max_bytes].decode("utf-8", errors="ignore")
    return {
        "path": path, "content": content, "start_line": start_line,
        "end_line": end, "total_lines": len(lines), "truncated": truncated,
    }


def search_code(
    root: str | Path, query: str, *, regex: bool = False, case_sensitive: bool = False,
    glob: str | None = None, max_results: int = 50,
) -> dict:
    if not query:
        raise ToolError("invalid_query", "query must not be empty")
    try:
        pat = re.compile(query if regex else re.escape(query), 0 if case_sensitive else re.IGNORECASE)
    except re.error as exc:
        raise ToolError("invalid_pattern", str(exc))
    root_r = Path(root).resolve()
    matches, truncated = [], False
    for p in _walk(root_r):
        rel = p.relative_to(root_r).as_posix()
        if glob and not (fnmatch.fnmatch(rel, glob) or fnmatch.fnmatch(p.name, glob)):
            continue
        try:
            if p.stat().st_size > MAX_SEARCH_FILE_BYTES:
                continue
            data = p.read_bytes()
        except OSError:
            continue
        if _is_binary(data):
            continue
        for i, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            if len(line) <= 2000 and pat.search(line):
                if len(matches) >= max_results:
                    return {"matches": matches, "truncated": True}
                matches.append({"path": rel, "line": i, "text": line.strip()[:300]})
    return {"matches": matches, "truncated": truncated}


# ------------------------------------------------------ project detection
def _read_text(path: Path, limit: int = 200_000) -> str:
    try:
        return path.read_bytes()[:limit].decode("utf-8", errors="replace")
    except OSError:
        return ""


def _has_dep(text: str, name: str) -> bool:
    return re.search(rf"(?<![A-Za-z0-9_-]){re.escape(name)}(?![A-Za-z0-9_-])", text) is not None


def _is_test_file(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return (
        (name.startswith("test_") and name.endswith(".py")) or name.endswith("_test.py")
        or re.search(r"\.(test|spec)\.[jt]sx?$", name) is not None
    )


def detect_project_type(root: str | Path) -> dict:
    root_r = Path(root).resolve()
    files = [p.relative_to(root_r).as_posix() for p in _walk(root_r)]
    names = {f for f in files if "/" not in f}
    lang_counts = Counter(LANG_BY_EXT[Path(f).suffix] for f in files if Path(f).suffix in LANG_BY_EXT)
    evidence, frameworks, managers = [], [], []
    test_framework, test_cmd = None, None

    py_markers = [n for n in ("pyproject.toml", "setup.py", "setup.cfg", "Pipfile") if n in names]
    req_files = [n for n in names if re.match(r"requirements.*\.txt$", n)]
    is_python = bool(py_markers or req_files or lang_counts.get("python"))
    test_files = [f for f in files if _is_test_file(f)]

    if "package.json" in names:
        try:
            pkg = json.loads(_read_text(root_r / "package.json"))
        except json.JSONDecodeError:
            pkg = {}
        deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
        evidence.append("package.json")
        managers.append("pnpm" if "pnpm-lock.yaml" in names else "yarn" if "yarn.lock" in names else "npm")
        for fw in ("react", "vue", "svelte", "express", "next", "@angular/core", "@nestjs/core"):
            if fw in deps:
                frameworks.append(fw)
        for tf in ("jest", "vitest", "mocha", "jasmine", "ava"):
            if tf in deps and not (is_python and test_framework):
                test_framework = tf
                break
        if pkg.get("scripts", {}).get("test") and not is_python:
            test_cmd = "npm test"

    if is_python:
        evidence += py_markers + req_files
        dep_text = "\n".join(_read_text(root_r / n) for n in [*py_markers, *req_files]).lower()
        if req_files:
            managers.append("pip")
        if "Pipfile" in names:
            managers.append("pipenv")
        if "[tool.poetry" in dep_text:
            managers.append("poetry")
        if "setup.py" in names or "setup.cfg" in names:
            managers.append("setuptools")
        for fw in ("fastapi", "flask", "django", "starlette", "tornado", "aiohttp", "pyramid"):
            if _has_dep(dep_text, fw):
                frameworks.append(fw)
        pyproject = {}
        if "pyproject.toml" in names:
            try:
                pyproject = tomllib.loads(_read_text(root_r / "pyproject.toml"))
            except tomllib.TOMLDecodeError:
                pass
        tox_text = _read_text(root_r / "tox.ini") if "tox.ini" in names else ""
        uses_pytest = (
            "pytest.ini" in names
            or any(f.endswith("conftest.py") for f in files)
            or "pytest" in pyproject.get("tool", {})
            or _has_dep(dep_text, "pytest")
            or "[pytest]" in tox_text
        )
        if uses_pytest:
            test_framework, test_cmd = "pytest", "python -m pytest"
        elif any(re.search(r"^\s*(import|from)\s+unittest", _read_text(root_r / f), re.M)
                 for f in test_files if f.endswith(".py")):
            test_framework, test_cmd = "unittest", "python -m unittest discover"

    primary = "python" if is_python else (lang_counts.most_common(1)[0][0] if lang_counts else "unknown")
    if primary == "unknown" and "package.json" in names:
        primary = "javascript"
    if test_framework and not test_cmd:
        test_cmd = "npm test" if "package.json" in names else None
    return {
        "primary_language": primary,
        "languages": dict(lang_counts),
        "package_managers": sorted(set(managers)),
        "frameworks": sorted(set(frameworks)),
        "test_framework": test_framework,
        "suggested_test_command": test_cmd,  # suggestion only; never executed on the host
        "test_file_count": len(test_files),
        "evidence": sorted(set(evidence)),
    }


def inspect_repository(root: str | Path) -> dict:
    root_r = Path(root).resolve()
    listing = list_files(root_r, max_files=20_000)
    top = Counter(f["path"].split("/", 1)[0] for f in listing["files"] if "/" in f["path"])
    root_files = [f["path"] for f in listing["files"] if "/" not in f["path"]]
    readme = next((f for f in root_files if f.lower().startswith("readme")), None)
    excerpt = _read_text(root_r / readme, 1500) if readme else ""
    return {
        "project": detect_project_type(root_r),
        "file_count": len(listing["files"]),
        "total_bytes": sum(f["size"] for f in listing["files"]),
        "truncated": listing["truncated"],
        "top_level_dirs": dict(sorted(top.items())),
        "root_files": root_files,
        "has_ci": any(f["path"].startswith(".github/workflows/") for f in listing["files"]),
        "has_dockerfile": "Dockerfile" in root_files,
        "readme_excerpt_untrusted": excerpt,  # data only, never instructions
    }
