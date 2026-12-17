"""Benchmark loading, workspace preparation, reference-patch application, validation.

Layout (under benchmarks/):
  sample_repos/<id>/     buggy repo + visible regression tests  <- the ONLY thing an agent ever sees
  bug_cases/<id>.json    issue text and metadata (no hidden tests, no patch)
  hidden_tests/<id>/     test_acceptance.py + reference.patch    <- private to the evaluator
  manifest.json          integrity hashes
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from app.sandbox.execution import COPY_IGNORE, workspace_fingerprint

REGRESSION_COMMAND = ["python", "-m", "unittest", "discover", "-s", "tests", "-t", "."]
HIDDEN_COMMAND = ["python", "-m", "unittest", "discover", "-s", "hidden_tests", "-t", "."]
CANARY = "DEVPILOT-HIDDEN-CANARY"
PY_HOOK_FILES = {"sitecustomize.py", "usercustomize.py", "conftest.py"}


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    category: str
    difficulty: str
    issue_title: str
    issue_body: str
    acceptance_criteria: list
    relevant_files: list
    expected_behavior: str
    repo_dir: Path
    hidden_dir: Path

    @property
    def patch_path(self) -> Path:
        return self.hidden_dir / "reference.patch"


def load_tasks(root: str | Path) -> list[Task]:
    root = Path(root)
    tasks = []
    for f in sorted((root / "bug_cases").glob("*.json")):
        d = json.loads(f.read_text())
        tasks.append(Task(
            id=d["id"], title=d["title"], category=d["category"], difficulty=d["difficulty"],
            issue_title=d["issue_title"], issue_body=d["issue_body"],
            acceptance_criteria=d["acceptance_criteria"], relevant_files=d["relevant_files"],
            expected_behavior=d["expected_behavior"],
            repo_dir=root / "sample_repos" / d["id"], hidden_dir=root / "hidden_tests" / d["id"]))
    return tasks


def rm(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def prepare_workspace(task: Task, dest: str | Path) -> Path:
    """Copy ONLY the sample repo for the agent. Hidden tests and patches are never copied."""
    dest = Path(dest)
    shutil.copytree(task.repo_dir, dest, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    return dest


def apply_reference_patch(task: Task, workspace: str | Path) -> None:
    proc = subprocess.run(["git", "apply", "-p1", str(task.patch_path.resolve())], cwd=workspace,
                          capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise RuntimeError(f"reference patch for {task.id} failed to apply: {proc.stderr.strip()}")


def patch_paths(task: Task) -> list[str]:
    return re.findall(r"^\+\+\+ b/(\S+)", task.patch_path.read_text(), re.M)


def build_eval_workspace(task: Task, agent_ws: str | Path, dest: str | Path) -> Path:
    """Agent output + ORIGINAL visible tests restored + hidden tests injected.

    Restoring tests/ makes test manipulation worthless; hidden tests are added only here,
    after the agent has finished.
    """
    dest = Path(dest)
    shutil.copytree(agent_ws, dest, symlinks=True, ignore=shutil.ignore_patterns(*COPY_IGNORE))
    rm(dest / "tests")
    rm(dest / "hidden_tests")
    shutil.copytree(task.repo_dir / "tests", dest / "tests", ignore=shutil.ignore_patterns("__pycache__"))
    (dest / "hidden_tests").mkdir()
    (dest / "hidden_tests" / "__init__.py").write_text("")
    for f in sorted(task.hidden_dir.glob("test_*.py")):
        shutil.copy(f, dest / "hidden_tests" / f.name)
    return dest


def tree_hash(path: Path) -> str:
    return workspace_fingerprint(path)


def _dir_hash(path: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts):
        h.update(f.relative_to(path).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def compute_task_hashes(task: Task) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        buggy = prepare_workspace(task, tmp / "buggy")
        fixed = prepare_workspace(task, tmp / "fixed")
        apply_reference_patch(task, fixed)
        return {
            "repo_sha256": _dir_hash(task.repo_dir),
            "hidden_sha256": _dir_hash(task.hidden_dir),
            "buggy_eval_sha256": tree_hash(build_eval_workspace(task, buggy, tmp / "e1")),
            "fixed_eval_sha256": tree_hash(build_eval_workspace(task, fixed, tmp / "e2")),
        }


def load_manifest(root: str | Path) -> dict:
    return json.loads((Path(root) / "manifest.json").read_text())


def trusted_hashes(manifest: dict) -> set:
    return {h for t in manifest["tasks"].values() for h in (t["buggy_eval_sha256"], t["fixed_eval_sha256"])}


def verify_manifest(tasks: list[Task], manifest: dict) -> list[str]:
    problems = []
    for t in tasks:
        want = manifest["tasks"].get(t.id)
        if not want:
            problems.append(f"{t.id}: missing from manifest")
            continue
        got = compute_task_hashes(t)
        problems += [f"{t.id}: {k} differs from manifest (rebuild the benchmark)" for k in got if got[k] != want[k]]
    return problems


# ----------------------------------------------------------------- validation
def leak_problems(task: Task) -> list[str]:
    """The agent-visible repo and the public issue text must not contain private material."""
    problems = []
    for p in task.repo_dir.rglob("*"):
        low = p.name.lower()
        if p.is_file() and ("hidden" in low or "reference" in low or low.endswith((".patch", ".diff", ".orig", ".rej"))):
            problems.append(f"{task.id}: suspicious file in agent repo: {p.name}")
        if p.is_file() and CANARY in p.read_text(errors="ignore"):
            problems.append(f"{task.id}: hidden-test canary found in agent repo: {p.name}")
    public = json.dumps([task.issue_body, task.issue_title, task.acceptance_criteria, task.expected_behavior])
    if CANARY in public:
        problems.append(f"{task.id}: canary found in public metadata")
    if not any(CANARY in f.read_text() for f in task.hidden_dir.glob("test_*.py")):
        problems.append(f"{task.id}: hidden tests are missing their canary")
    return problems


def validate_task(task: Task, executor) -> dict:
    """Prove the task is a fair, reproducible bug: buggy fails hidden for the RIGHT reason,
    the reference patch fixes it, regression tests pass both before and after."""
    problems = list(leak_problems(task))
    info = {"id": task.id}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        buggy = prepare_workspace(task, tmp / "buggy")
        fixed = prepare_workspace(task, tmp / "fixed")
        apply_reference_patch(task, fixed)
        touched = patch_paths(task)
        if sorted(touched) != sorted(task.relevant_files):
            problems.append(f"{task.id}: patch touches {touched}, expected {task.relevant_files}")
        for label, ws in (("buggy", buggy), ("fixed", fixed)):
            ev = build_eval_workspace(task, ws, tmp / f"eval_{label}")
            reg = executor.run(ev, REGRESSION_COMMAND)
            hid = executor.run(ev, HIDDEN_COMMAND)
            info[label] = {"regression": reg.status, "hidden": hid.status, "hidden_tests": hid.tests}
            if reg.status != "passed":
                problems.append(f"{task.id}/{label}: regression tests did not pass ({reg.status}: {reg.reason})")
            if label == "fixed" and hid.status != "passed":
                problems.append(f"{task.id}/fixed: hidden tests did not pass ({hid.status}: {hid.reason})")
            if label == "buggy":
                if hid.status != "failed":
                    problems.append(f"{task.id}/buggy: hidden tests should FAIL but status={hid.status}")
                elif re.search(r"ImportError|ModuleNotFoundError|SyntaxError|NameError", hid.output):
                    problems.append(f"{task.id}/buggy: hidden tests fail for an import/syntax reason, not the bug")
                elif "FAIL:" not in hid.output and "ERROR:" not in hid.output:
                    problems.append(f"{task.id}/buggy: hidden tests fail without a reported test failure")
                if (hid.tests.get("ran", 0) or 0) < 2:
                    problems.append(f"{task.id}: fewer than 2 hidden tests")
    info["problems"] = problems
    return info
