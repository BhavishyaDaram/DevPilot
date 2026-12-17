"""Where evaluation tests run.

* SandboxExecutor  - real Docker isolation. The ONLY executor allowed for agent output.
* HostTrustedExecutor - runs on the host, but ONLY a workspace whose exact content hash is a
  known benchmark fixture (buggy or reference-fixed tree authored in this repo). Anything
  else, including any symlink, is refused, so agent-written code can never run on the host.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Protocol

from app.sandbox.docker_manager import DockerManager, default_runner
from app.sandbox.execution import (COPY_IGNORE, SANDBOX_ERROR, SandboxResult, classify_exit,
                                   execute_in_sandbox, parse_test_counts, workspace_fingerprint)
from app.sandbox.policies import SandboxPolicy


class TestExecutor(Protocol):
    name: str
    isolation: str

    def run(self, workspace: Path, command: list) -> SandboxResult: ...


class SandboxExecutor:
    name = "docker-sandbox"
    isolation = "Docker container: no network, non-root, resource-limited, private workspace copy"

    def __init__(self, manager: DockerManager | None = None, policy: SandboxPolicy | None = None, run_id: str = "eval"):
        self._m, self._policy, self._run_id, self._n = manager or DockerManager(), policy, run_id, 0

    def run(self, workspace: Path, command: list) -> SandboxResult:
        self._n += 1
        return execute_in_sandbox(self._m, workspace, command, "unittest", run_id=self._run_id,
                                  attempt=self._n, policy=self._policy)


class HostTrustedExecutor:
    name = "host-trusted-fixtures"
    isolation = "NO container. Only runs byte-exact, hash-verified benchmark fixtures authored in this repository."

    def __init__(self, trusted_tree_hashes: set, timeout: int = 60):
        self._trusted, self._timeout = set(trusted_tree_hashes), timeout

    def run(self, workspace: Path, command: list) -> SandboxResult:
        tmp = Path(tempfile.mkdtemp(prefix="devpilot-trusted-"))
        copy = tmp / "ws"
        try:
            shutil.copytree(workspace, copy, symlinks=True, ignore=shutil.ignore_patterns(*COPY_IGNORE))
            if any(os.path.islink(os.path.join(d, n)) for d, ds, fs in os.walk(copy) for n in [*ds, *fs]):
                return SandboxResult(SANDBOX_ERROR, None, reason="refused: workspace contains symlinks", command=list(command))
            if workspace_fingerprint(copy) not in self._trusted:
                return SandboxResult(SANDBOX_ERROR, None, reason="refused: workspace is not a known trusted benchmark fixture; use the docker executor", command=list(command))
            argv = [sys.executable if c == "python" and i == 0 else c for i, c in enumerate(command)]
            argv.insert(1, "-B")
            started = time.monotonic()
            out = default_runner(argv, self._timeout, 1_000_000, cwd=str(copy),
                                 env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"})
            counts = parse_test_counts(f"{out.stdout}\n{out.stderr}", "unittest")
            status, reason = classify_exit(out.returncode, out.timed_out, False, "unittest", counts)
            return SandboxResult(status, None if out.timed_out else out.returncode, out.stdout, out.stderr,
                                 round(time.monotonic() - started, 3), out.timed_out, False, out.dropped_bytes > 0,
                                 counts, "host-trusted", "host", list(command), reason)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
