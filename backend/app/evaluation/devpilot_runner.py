"""Benchmark runner executing the DevPilot agent pipeline against a benchmark task workspace."""
from __future__ import annotations

import subprocess
from pathlib import Path

from app.agents.coder import CoderAgent
from app.agents.context import ContextProvider
from app.agents.debugger import DebuggerAgent
from app.agents.planner import PlannerAgent
from app.agents.reviewer import ReviewerAgent
from app.evaluation.runners import AgentRunRecord, RunnerInput, TokenMeter
from app.orchestration.debug_loop import CoderTask, run_validation_loop
from app.services.llm.base import LLMProvider
from app.tools.git_tools import get_git_diff


def _git(ws: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=devpilot", "-c", "user.email=devpilot@local", *args],
        cwd=ws,
        check=True,
        capture_output=True,
        timeout=60,
    )


class DevPilotRunner:
    name = "devpilot-agent"
    kind = "agent"
    description = "The full DevPilot agent pipeline (Planner, Coder, Docker test/debug loop, independent Reviewer)."

    def __init__(self, llm: LLMProvider, run_tests, max_retries: int = 3):
        self.llm = llm
        self.run_tests = run_tests
        self.max_retries = max_retries

    def run(self, inp: RunnerInput) -> AgentRunRecord:
        ws = Path(inp.workspace)
        _git(ws, "init", "-q", "-b", "main")
        _git(ws, "add", "-A")
        _git(ws, "commit", "-qm", "baseline")

        meter = TokenMeter(self.llm)
        ctx = ContextProvider(None, None)
        plan, _ = PlannerAgent(meter, ctx).plan(ws, inp.issue_title, inp.issue_body)
        coder = CoderAgent(meter, ctx)
        coder.apply(CoderTask(str(ws), 0, None, plan))
        sandbox_failures = 0

        def tests(attempt: int):
            nonlocal sandbox_failures
            res = self.run_tests(str(ws), attempt, inp.task_id)
            sandbox_failures += res.status == "sandbox_error"
            return res

        outcome = run_validation_loop(
            workspace=ws,
            coder=coder,
            debugger=DebuggerAgent(meter, ctx),
            run_tests=tests,
            plan=plan,
            max_retries=self.max_retries,
        )
        approved: bool | None = False
        if outcome.status == "ready_for_review":
            last = outcome.final_result
            report = ReviewerAgent(meter, ctx).review(
                ws,
                inp.issue_title,
                inp.issue_body,
                plan,
                get_git_diff(ws),
                {"status": last.status, "exit_code": last.exit_code, "tests": last.tests},
                last.output[-1500:],
            )
            approved = report.approved

        in_tokens, out_tokens = meter.usage()
        return AgentRunRecord(
            retries_used=outcome.retries_used,
            reviewer_approved=approved,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            sandbox_failures=sandbox_failures,
            notes=f"loop outcome: {outcome.status}",
        )
