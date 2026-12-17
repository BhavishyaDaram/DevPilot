"""Run a command in an isolated container against a private COPY of the workspace.

Guarantees:
  * Repository code never runs on the host; if Docker is unusable the result is
    `sandbox_error` (there is no host fallback).
  * The real workspace is never mounted, so tests cannot tamper with it.
  * `passed` requires exit code 0 AND at least one test confirmed passing.
  * The container and the scratch copy are always removed.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.sandbox.docker_manager import DockerManager, SandboxUnavailable
from app.sandbox.policies import PolicyError, SandboxPolicy, build_run_argv
from app.tools.base import logger
from app.tools.repository import _walk

PASSED, FAILED, ERROR = "passed", "failed", "error"
TIMEOUT, OOM, NO_TESTS = "timeout", "oom", "no_tests"
UNVERIFIED, SANDBOX_ERROR = "unverified", "sandbox_error"
COPY_IGNORE = (".git", "node_modules", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", ".tox")


@dataclass
class SandboxResult:
    status: str
    exit_code: int | None
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    timed_out: bool = False
    oom_killed: bool = False
    output_truncated: bool = False
    tests: dict = field(default_factory=dict)
    container_name: str = ""
    image: str = ""
    command: list = field(default_factory=list)
    reason: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def output(self) -> str:
        return f"{self.stdout}\n{self.stderr}".strip()


def parse_test_counts(output: str, framework: str) -> dict:
    c = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    if framework == "pytest":
        for n, word in re.findall(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)\b", output[-3000:]):
            key = {"passed": "passed", "failed": "failed", "skipped": "skipped"}.get(word, "errors" if word.startswith("error") else None)
            if key:
                c[key] += int(n)
    else:  # unittest
        m = re.search(r"^Ran (\d+) tests?", output, re.M)
        ran = int(m.group(1)) if m else 0
        for key, n in re.findall(r"(failures|errors|skipped)=(\d+)", output[-500:]):
            c["failed" if key == "failures" else key] += int(n)
        c["passed"] = max(ran - c["failed"] - c["errors"] - c["skipped"], 0)
        c["ran"] = ran
    c["total"] = c["passed"] + c["failed"] + c["errors"] + c["skipped"]
    return c


def _classify(rc: int, timed_out: bool, oom: bool, framework: str, counts: dict) -> tuple[str, str | None]:
    if timed_out:
        return TIMEOUT, "wall-clock timeout exceeded"
    if oom:
        return OOM, "container exceeded its memory limit"
    if rc in (125, 126, 127):
        return SANDBOX_ERROR, f"docker/container could not start the command (exit {rc})"
    if rc == 0:
        if framework == "unittest" and counts.get("ran") == 0:
            return NO_TESTS, "no tests were collected"
        if counts["passed"] > 0 and counts["failed"] == 0 and counts["errors"] == 0:
            return PASSED, None
        return UNVERIFIED, "exit code 0 but a passing test count could not be confirmed"
    if rc == 5:
        return NO_TESTS, "no tests were collected"
    if rc == 1:
        return FAILED, None
    if rc == 137:
        return ERROR, "process killed by SIGKILL"
    return ERROR, f"test run did not complete normally (exit {rc})"


classify_exit = _classify  # public alias for the evaluation executors


def _copy_workspace(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns(*COPY_IGNORE))
    # Make the private copy writable for the unprivileged container user.
    # Symlinks are skipped so chmod can never touch a file outside the copy.
    for dirpath, dirnames, filenames in os.walk(dst):
        for name in [*dirnames, *filenames]:
            p = os.path.join(dirpath, name)
            if not os.path.islink(p):
                os.chmod(p, os.stat(p).st_mode | (0o777 if os.path.isdir(p) else 0o666))
    os.chmod(dst, 0o777)


def workspace_fingerprint(root: str | Path) -> str:
    """Stable hash of all non-ignored regular files; detects 'coder changed nothing'."""
    root_r = Path(root).resolve()
    h = hashlib.sha256()
    for p in _walk(root_r):
        h.update(p.relative_to(root_r).as_posix().encode() + b"\0")
        h.update(p.read_bytes() + b"\0")
    return h.hexdigest()


def execute_in_sandbox(
    manager: DockerManager, workspace: str | Path, command: list, framework: str, *,
    run_id: str, attempt: int = 0, policy: SandboxPolicy | None = None,
) -> SandboxResult:
    policy = policy or SandboxPolicy()
    base = dict(command=list(command), image=policy.image)
    try:
        policy.validate()
    except PolicyError as exc:
        return SandboxResult(SANDBOX_ERROR, None, reason=f"policy rejected: {exc}", **base)
    ws = Path(workspace).resolve()
    if not ws.is_dir():
        return SandboxResult(SANDBOX_ERROR, None, reason="workspace is not a directory", **base)
    if "docker.sock" in str(ws):
        return SandboxResult(SANDBOX_ERROR, None, reason="refusing to mount a docker socket path", **base)
    try:
        manager.check_available()
        if not manager.image_exists(policy.image):
            return SandboxResult(SANDBOX_ERROR, None, reason=f"sandbox image {policy.image} is not built", **base)
    except SandboxUnavailable as exc:
        return SandboxResult(SANDBOX_ERROR, None, reason=str(exc), **base)

    name = f"devpilot-{run_id}-{attempt}-{uuid.uuid4().hex[:8]}"
    parent = Path(tempfile.mkdtemp(prefix="devpilot-sbx-"))  # 0700; holds the copy
    scratch = parent / "workspace"
    started = time.monotonic()
    try:
        _copy_workspace(ws, scratch)
        argv = build_run_argv(policy, name, str(scratch), list(command))
        logger.info("sandbox run name=%s image=%s cmd=%s", name, policy.image, command)
        out = manager.run_container(argv, policy.timeout_seconds, policy.max_output_bytes)
        oom = False if out.timed_out else manager.oom_killed(name)
        counts = parse_test_counts(f"{out.stdout}\n{out.stderr}", framework)
        status, reason = _classify(out.returncode, out.timed_out, oom, framework, counts)
        return SandboxResult(
            status, None if out.timed_out else out.returncode, out.stdout, out.stderr,
            round(time.monotonic() - started, 3), out.timed_out, oom, out.dropped_bytes > 0,
            counts, name, reason=reason, **base,
        )
    except Exception as exc:  # any failure around the container is a sandbox error, never a host fallback
        return SandboxResult(SANDBOX_ERROR, None, container_name=name, reason=f"{type(exc).__name__}: {exc}",
                             duration_seconds=round(time.monotonic() - started, 3), **base)
    finally:
        manager.remove(name)
        shutil.rmtree(parent, ignore_errors=True)
