"""Bounded test -> debug -> code -> test loop.

The Coder is an interface (`Coder` protocol); the real Coder agent is a later
milestone. This loop is plain Python around the pure `next_step` router so it
can later be wrapped as LangGraph nodes without changing behaviour.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from app.agents.debugger import DebuggerAgent, Diagnosis
from app.orchestration.routing import MAX_RETRIES, next_step
from app.sandbox.execution import SandboxResult, workspace_fingerprint
from app.tools.base import logger


@dataclass
class CoderTask:
    workspace: str
    attempt: int
    diagnosis: Diagnosis | None = None
    plan: object = None
    test_output: str = ""


class Coder(Protocol):
    def apply(self, task: CoderTask) -> object: ...


@dataclass
class AttemptRecord:
    attempt: int
    result: SandboxResult
    diagnosis: Diagnosis | None = None
    workspace_hash: str = ""


@dataclass
class LoopOutcome:
    status: str  # ready_for_review | retries_exhausted | sandbox_error | environment_failure | no_progress | coder_error | timeout
    retries_used: int
    attempts: list = field(default_factory=list)

    @property
    def final_result(self) -> SandboxResult:
        return self.attempts[-1].result


_STOP_TO_STATUS = {
    "review": "ready_for_review", "stop_sandbox_error": "sandbox_error",
    "stop_environment": "environment_failure", "stop_retries_exhausted": "retries_exhausted",
}


def run_validation_loop(
    *, workspace: str | Path, coder: Coder, debugger: DebuggerAgent,
    run_tests: Callable[[int], SandboxResult], plan: object = None,
    max_retries: int = MAX_RETRIES, max_total_seconds: float = 900,
    on_event: Callable[[dict], None] | None = None, clock: Callable[[], float] = time.monotonic,
) -> LoopOutcome:
    emit = on_event or (lambda e: None)
    start, retries, history, attempts = clock(), 0, [], []
    result = run_tests(0)
    while True:
        rec = AttemptRecord(retries, result, workspace_hash=workspace_fingerprint(workspace))
        attempts.append(rec)
        emit({"type": "tests_finished", "attempt": retries, "status": result.status, "exit_code": result.exit_code})
        analysis = None if result.status in ("passed", "sandbox_error") else debugger.analyze(result, workspace)
        step = next_step(result.status, retries, analysis.fixable_by_coder if analysis else True, max_retries)
        if step != "debug":
            emit({"type": "loop_finished", "step": step, "retries_used": retries})
            return LoopOutcome(_STOP_TO_STATUS[step], retries, attempts)
        if clock() - start > max_total_seconds:
            return LoopOutcome("timeout", retries, attempts)

        diagnosis = debugger.diagnose(analysis, result, history, workspace)
        history.append(diagnosis)
        rec.diagnosis = diagnosis
        emit({"type": "diagnosis", "attempt": retries, "category": diagnosis.category, "repeated": diagnosis.repeated_failure})

        before = workspace_fingerprint(workspace)
        try:
            coder.apply(CoderTask(str(workspace), retries + 1, diagnosis, plan, test_output=result.output[-6000:]))
        except Exception as exc:
            logger.error("coder failed: %s", type(exc).__name__)
            emit({"type": "coder_error", "error": type(exc).__name__})
            return LoopOutcome("coder_error", retries, attempts)
        if workspace_fingerprint(workspace) == before:
            emit({"type": "no_progress"})  # identical code would give identical results; don't burn a retry
            return LoopOutcome("no_progress", retries, attempts)
        retries += 1
        result = run_tests(retries)
