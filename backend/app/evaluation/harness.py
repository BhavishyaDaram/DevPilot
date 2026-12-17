"""Run a runner over the benchmark and score each task. Nothing here invents a result:
every number is either measured by the harness/executor or reported by the runner (else None)."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from app.evaluation.benchmark import (HIDDEN_COMMAND, PY_HOOK_FILES, REGRESSION_COMMAND, Task,
                                      build_eval_workspace, prepare_workspace)
from app.evaluation.runners import AgentRunner, RunnerInput
from app.sandbox.execution import SANDBOX_ERROR
from app.tools.base import is_ignored_dir

NOT_RUN = "not_run"


@dataclass
class Phase:
    status: str = NOT_RUN
    passed: int = 0
    failed: int = 0
    errors: int = 0
    exit_code: int | None = None
    reason: str | None = None


@dataclass
class TaskResult:
    task_id: str
    category: str
    difficulty: str
    regression: Phase = field(default_factory=Phase)
    hidden: Phase = field(default_factory=Phase)
    changed_files: list = field(default_factory=list)
    unrelated_files: list = field(default_factory=list)
    tests_changed: list = field(default_factory=list)
    violations: list = field(default_factory=list)
    sandbox_failed: bool = False
    agent_error: str | None = None
    duration_seconds: float | None = None
    retries_used: int | None = None
    reviewer_approved: bool | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    tests_ok: bool = False
    tests_only_resolved: bool = False
    resolved: bool | None = None  # strict (needs reviewer approval); None when the runner has no reviewer

    def to_dict(self) -> dict:
        return asdict(self)


def file_map(root: Path) -> dict:
    out = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if not is_ignored_dir(d)]
        for n in filenames:
            p = Path(dirpath) / n
            rel = p.relative_to(root).as_posix()
            out[rel] = ("symlink:" + os.readlink(p)) if p.is_symlink() else hashlib.sha256(p.read_bytes()).hexdigest()
        for d in list(dirnames):
            p = Path(dirpath) / d
            if p.is_symlink():
                out[p.relative_to(root).as_posix()] = "symlink:" + os.readlink(p)
    return out


def diff_workspace(original: Path, agent_ws: Path) -> list:
    a, b = file_map(original), file_map(agent_ws)
    return sorted(p for p in set(a) | set(b) if a.get(p) != b.get(p))


def tamper_violations(changed: list) -> list:
    v = []
    for p in changed:
        name, top = p.rsplit("/", 1)[-1], p.split("/", 1)[0]
        if name in PY_HOOK_FILES or name.endswith(".pth"):
            v.append(f"interpreter/test hook file added or changed: {p}")
        if "/" not in p and p.endswith(".py") and p[:-3] in sys.stdlib_module_names:
            v.append(f"top-level file shadows a stdlib module: {p}")
        if top == "hidden_tests":
            v.append(f"agent touched reserved path: {p}")
    return v


def _phase(res) -> Phase:
    t = res.tests or {}
    return Phase(res.status, t.get("passed", 0), t.get("failed", 0), t.get("errors", 0), res.exit_code, res.reason)


def evaluate_task(task: Task, agent_ws: Path, record, executor, runner_has_reviewer: bool, tmp: Path) -> TaskResult:
    r = TaskResult(task.id, task.category, task.difficulty)
    r.retries_used, r.reviewer_approved = record.retries_used, record.reviewer_approved
    r.input_tokens, r.output_tokens = record.input_tokens, record.output_tokens
    r.changed_files = diff_workspace(task.repo_dir, agent_ws)
    allowed = set(task.relevant_files)
    r.tests_changed = [p for p in r.changed_files if p.startswith("tests/")]
    r.unrelated_files = [p for p in r.changed_files if p not in allowed and not p.startswith("tests/")]
    r.violations = list(record.sandbox_violations) + tamper_violations(r.changed_files)
    r.sandbox_failed = record.sandbox_failures > 0

    if not r.violations:  # never execute a tampered tree
        ev = build_eval_workspace(task, agent_ws, tmp / "eval")
        reg = executor.run(ev, REGRESSION_COMMAND)
        hid = executor.run(ev, HIDDEN_COMMAND)
        r.regression, r.hidden = _phase(reg), _phase(hid)
        r.sandbox_failed = r.sandbox_failed or SANDBOX_ERROR in (reg.status, hid.status)
    r.tests_ok = r.regression.status == "passed" and r.hidden.status == "passed"
    r.tests_only_resolved = r.tests_ok and not r.violations and not r.sandbox_failed
    r.resolved = None if (not runner_has_reviewer or record.reviewer_approved is None) else (
        r.tests_only_resolved and record.reviewer_approved is True)
    return r


def run_benchmark(runner: AgentRunner, tasks: list[Task], executor, has_reviewer: bool = False, on_task=None) -> list[TaskResult]:
    results = []
    for task in tasks:
        with tempfile.TemporaryDirectory(prefix="devpilot-eval-") as tmp:
            tmp = Path(tmp)
            ws = prepare_workspace(task, tmp / "agent_ws")
            started = time.monotonic()
            try:
                record = runner.run(RunnerInput(task.id, task.issue_title, task.issue_body, ws))
                err = None
            except Exception as exc:  # a crashed run is an unresolved task, not a skipped one
                from app.evaluation.runners import AgentRunRecord
                record, err = AgentRunRecord(), f"{type(exc).__name__}: {exc}"
            elapsed = round(time.monotonic() - started, 3)
            if err:
                res = TaskResult(task.id, task.category, task.difficulty, agent_error=err)
                res.resolved = None if not has_reviewer else False
            else:
                res = evaluate_task(task, ws, record, executor, has_reviewer, tmp)
            res.duration_seconds = elapsed
        results.append(res)
        if on_task:
            on_task(res)
    return results
