"""DevPilot workflow engine coordinating repository acquisition, agents, sandbox testing, review, and approval."""
from __future__ import annotations

import re
import shutil
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path

from app.agents.coder import CoderAgent
from app.agents.context import ContextProvider
from app.agents.debugger import DebuggerAgent, Diagnosis
from app.agents.planner import PlannerAgent
from app.agents.reviewer import ReviewerAgent
from app.agents.schemas import Plan
from app.database.base import TERMINAL
from app.evaluation.runners import TokenMeter
from app.orchestration.debug_loop import CoderTask, run_validation_loop
from app.rag.indexer import RepositoryIndexer
from app.rag.retriever import Retriever
from app.sandbox.execution import workspace_fingerprint
from app.tools.base import ToolError, logger
from app.tools.git_tools import branch_exists_local, branch_exists_remote, commit_changes, create_branch, get_git_diff, push_branch, stage_changes
from app.tools.github_tools import check_token_capabilities, create_pull_request, validate_repository_and_issue
from app.tools.repository import clone_repository, inspect_repository

STEPS = ("acquire", "analyze", "plan", "branch", "code", "validate", "review")
STAGE_AGENTS = {
    "acquire": "GitHub / Git",
    "analyze": "Inspector / RAG Indexer",
    "plan": "Planner",
    "branch": "Git",
    "code": "Coder",
    "validate": "Docker Sandbox / Debugger",
    "review": "Reviewer",
    "publish": "Human / GitHub",
}
RESUMABLE_STATUSES = {"failed", "tests_failed", "environment_failure", "sandbox_error", "review_rejected"}
TRANSIENT_GITHUB_CODES = {"network_error", "timeout"}
LOOP_TO_STATUS = {
    "ready_for_review": None,
    "retries_exhausted": "tests_failed",
    "environment_failure": "environment_failure",
    "sandbox_error": "sandbox_error",
    "no_progress": "tests_failed",
    "coder_error": "failed",
    "timeout": "failed",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _elapsed(started_iso: str, finished_iso: str) -> float | None:
    if not started_iso or not finished_iso:
        return None
    try:
        delta = (datetime.fromisoformat(finished_iso) - datetime.fromisoformat(started_iso)).total_seconds()
        return round(max(0.0, delta), 3)
    except ValueError:
        return None


class ApprovalError(RuntimeError):
    """Raised when approval or publishing cannot proceed."""


class StageFailure(Exception):
    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class RunState:
    run_id: str
    repository_id: int | None
    owner: str
    repo: str
    issue_number: int
    requested_by: str = ""
    status: str = "queued"
    phase: str = ""
    error: str = ""
    default_branch: str = ""
    head_commit: str = ""
    workspace: str = ""
    branch: str = ""
    issue: dict = field(default_factory=dict)
    project: dict = field(default_factory=dict)
    index: dict = field(default_factory=dict)
    context: list = field(default_factory=list)
    plan: dict = field(default_factory=dict)
    test_runs: list = field(default_factory=list)
    diagnoses: list = field(default_factory=list)
    retries_used: int = 0
    diff: dict = field(default_factory=dict)
    review: dict = field(default_factory=dict)
    review_rounds: int = 0
    reviewed_hash: str = ""
    commit_sha: str = ""
    pr: dict = field(default_factory=dict)
    tokens: dict = field(default_factory=lambda: {"input": 0, "output": 0, "complete": True})
    started_at: str = ""
    finished_at: str = ""
    duration_seconds: float | None = None
    capabilities: dict = field(default_factory=dict)
    stages: list = field(default_factory=list)
    workflow_engine: str = "native"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "RunState":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


class Pipeline:
    def __init__(
        self,
        *,
        store,
        github,
        llm,
        vectors,
        run_tests,
        workspace_root: str,
        github_token: str = "",
        clone=None,
        push=push_branch,
        max_retries: int = 3,
        max_review_rounds: int = 1,
        require_tests: bool = True,
        workflow_engine: str = "native",
    ):
        self.store = store
        self.github = github
        self.llm = llm
        self.vectors = vectors
        self.run_tests = run_tests
        self.workspace_root = workspace_root
        self.token = github_token
        self._custom_clone = clone is not None
        self.clone = clone or (lambda url, root, run_id, token: clone_repository(url, root, run_id, token=token or None))
        self.push = push
        self.max_retries = max_retries
        self.max_review_rounds = max_review_rounds
        self.require_tests = require_tests
        self.workflow_engine = workflow_engine if workflow_engine in ("native", "langgraph") else "native"
        self._checkpointer = self._init_checkpointer() if self.workflow_engine == "langgraph" else None
        self._locks: dict = {}
        self._meters: dict = {}
        self._guard = threading.Lock()

    @staticmethod
    def _init_checkpointer():
        from langgraph.checkpoint.memory import MemorySaver
        return MemorySaver()

    def _lock(self, run_id: str):
        with self._guard:
            return self._locks.setdefault(run_id, threading.Lock())

    def _safe(self, text: str) -> str:
        text = str(text)
        if self.token:
            text = text.replace(self.token, "***")
        return re.sub(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}", "***", text)[:2000]

    def _ev(self, state: RunState, type_: str, data: dict | None = None) -> None:
        self.store.add_event(state.run_id, type_, data or {})

    def _save(self, state: RunState) -> None:
        self.store.save_state(state.run_id, state.to_dict())

    def load(self, run_id: str) -> RunState:
        run = self.store.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        return RunState.from_dict(run["state"])

    def create_run(self, repository_id: int, issue_number: int, requested_by: str = "") -> str:
        repo = self.store.get_repository(repository_id)
        if repo is None:
            raise KeyError(f"repository {repository_id}")
        run_id = uuid.uuid4().hex[:12]
        state = RunState(
            run_id,
            repository_id,
            repo["owner"],
            repo["name"],
            issue_number,
            requested_by,
            default_branch=repo["default_branch"],
            workflow_engine=self.workflow_engine,
        )
        self.store.create_run(run_id, repository_id, issue_number, state.to_dict())
        self._ev(state, "run_created", {"repository": f"{repo['owner']}/{repo['name']}", "issue": issue_number, "engine": self.workflow_engine})
        return run_id

    def _agents(self, state: RunState):
        meter = self._meters.setdefault(state.run_id, TokenMeter(self.llm))
        retriever = Retriever(self.vectors) if state.repository_id is not None else None
        ctx = ContextProvider(retriever, state.repository_id, f"{state.owner}/{state.repo}", state.default_branch)
        return (
            PlannerAgent(meter, ctx),
            CoderAgent(meter, ctx),
            DebuggerAgent(meter, ctx),
            ReviewerAgent(meter, ctx, self.require_tests),
            meter,
        )

    def _retry_transient(self, fn, *, tool_calls: list, name: str, attempts: int = 3):
        last_exc = None
        for idx in range(attempts):
            t0 = time.monotonic()
            try:
                out = fn()
                tool_calls.append({"tool": name, "status": "ok", "duration_seconds": round(time.monotonic() - t0, 3), "detail": f"attempt {idx + 1}"})
                return out
            except ToolError as exc:
                last_exc = exc
                tool_calls.append({"tool": name, "status": "error", "duration_seconds": round(time.monotonic() - t0, 3), "detail": self._safe(f"{exc.code}: {exc.message}")})
                if exc.code not in TRANSIENT_GITHUB_CODES or idx == attempts - 1:
                    raise
                time.sleep(0.5 * (idx + 1))
        assert last_exc is not None
        raise last_exc

    def _step_acquire(self, state: RunState, tool_calls: list | None = None) -> str:
        calls = tool_calls if tool_calls is not None else []
        meta, issue = self._retry_transient(
            lambda: validate_repository_and_issue(self.github, state.owner, state.repo, state.issue_number),
            tool_calls=calls,
            name="github.validate_repository_and_issue",
        )
        state.issue = issue.to_dict()
        state.default_branch = meta.default_branch
        state.capabilities = check_token_capabilities(meta)
        self._ev(state, "issue_fetched", {
            "title": issue.title,
            "labels": issue.labels,
            "state": issue.state,
            "default_branch": meta.default_branch,
            "private": meta.private,
        })

        ws_existing = Path(state.workspace) if state.workspace else None
        if ws_existing and ws_existing.is_dir() and (ws_existing / ".git").is_dir():
            calls.append({"tool": "git.reuse_workspace", "status": "ok", "duration_seconds": 0.0, "detail": f"reused existing clone at {state.head_commit[:8]}"})
            return f"Reused workspace for {state.owner}/{state.repo}#{state.issue_number} ({state.default_branch})"

        stale_run_dir = Path(self.workspace_root).resolve() / state.run_id
        if stale_run_dir.exists():
            shutil.rmtree(stale_run_dir, ignore_errors=True)

        clone_url = f"https://github.com/{state.owner}/{state.repo}"

        def do_clone():
            if self._custom_clone:
                return self.clone(clone_url, self.workspace_root, state.run_id, self.token)
            return clone_repository(clone_url, self.workspace_root, state.run_id, token=self.token or None, branch=meta.default_branch)

        t0 = time.monotonic()
        try:
            info = do_clone()
            calls.append({"tool": "git.clone_repository", "status": "ok", "duration_seconds": round(time.monotonic() - t0, 3), "detail": f"branch={info.get('default_branch')} commit={info.get('head_commit', '')[:8]}"})
        except ToolError as exc:
            calls.append({"tool": "git.clone_repository", "status": "error", "duration_seconds": round(time.monotonic() - t0, 3), "detail": self._safe(f"{exc.code}: {exc.message}")})
            if exc.code in ("network_error", "timeout", "clone_failed") and not self._custom_clone:
                time.sleep(0.5)
                t1 = time.monotonic()
                info = do_clone()
                calls.append({"tool": "git.clone_repository", "status": "ok", "duration_seconds": round(time.monotonic() - t1, 3), "detail": f"retry branch={info.get('default_branch')}"})
            else:
                raise

        state.workspace = info["path"]
        state.head_commit = info["head_commit"]
        self._ev(state, "repository_cloned", {"commit": state.head_commit, "branch": state.default_branch})
        return f"Fetched #{state.issue_number} ({issue.title[:60]}) and cloned {state.default_branch}@{state.head_commit[:8]}"

    def _step_analyze(self, state: RunState, tool_calls: list | None = None) -> str:
        calls = tool_calls if tool_calls is not None else []
        t0 = time.monotonic()
        info = inspect_repository(state.workspace)
        state.project = {**info["project"], "file_count": info["file_count"], "top_level_dirs": info["top_level_dirs"]}
        calls.append({"tool": "repository.inspect", "status": "ok", "duration_seconds": round(time.monotonic() - t0, 3), "detail": f"{state.project.get('primary_language')} ({state.project.get('test_framework') or 'none'})"})
        self._ev(state, "repository_inspected", state.project)

        if state.repository_id is not None:
            t1 = time.monotonic()
            rep = RepositoryIndexer(self.vectors, self.store).index(
                state.repository_id,
                f"{state.owner}/{state.repo}",
                state.default_branch,
                state.workspace,
                state.head_commit,
            )
            state.index = {k: (len(v) if isinstance(v, list) else v) for k, v in rep.to_dict().items() if k != "skipped"}
            state.index["status"] = rep.status
            calls.append({"tool": "rag.index", "status": rep.status, "duration_seconds": round(time.monotonic() - t1, 3), "detail": f"+{state.index.get('added', 0)} ~{state.index.get('modified', 0)} ={state.index.get('unchanged', 0)}"})
            self._ev(state, "indexing_finished", state.index)
        return f"{state.project.get('primary_language', 'unknown')} project, {state.project.get('file_count', 0)} files, test={state.project.get('test_framework') or 'none'}"

    def _step_plan(self, state: RunState, planner: PlannerAgent, tool_calls: list | None = None) -> str:
        calls = tool_calls if tool_calls is not None else []
        t0 = time.monotonic()
        plan, items = planner.plan(state.workspace, state.issue["title"], state.issue["body"])
        state.plan = plan.to_dict()
        state.context = [{"citation": i.citation, "status": i.status, "source": i.source} for i in items]
        calls.append({"tool": "rag.retrieve", "status": "ok", "duration_seconds": round(time.monotonic() - t0, 3), "detail": f"{len(items)} context chunks"})
        self._ev(state, "retrieval", {"chunks": state.context})
        self._ev(state, "plan_created", {"summary": plan.issue_summary, "files": plan.relevant_files, "criteria": plan.acceptance_criteria})
        return f"Planned changes across {len(plan.relevant_files)} file(s): {plan.issue_summary[:80]}"

    def _step_branch(self, state: RunState, tool_calls: list | None = None) -> str:
        calls = tool_calls if tool_calls is not None else []
        t0 = time.monotonic()
        base_name = state.branch or f"devpilot/issue-{state.issue_number}-{state.run_id}"
        candidate = base_name
        if not state.branch and not self._custom_clone:
            suffix = 2
            while branch_exists_remote(state.workspace, candidate, token=self.token or None):
                candidate = f"{base_name}-{suffix}"
                suffix += 1
        elif state.branch and not branch_exists_local(state.workspace, state.branch) and not self._custom_clone:
            if branch_exists_remote(state.workspace, state.branch, token=self.token or None):
                candidate = f"{base_name}-{uuid.uuid4().hex[:4]}"

        res = create_branch(state.workspace, candidate)
        state.branch = res["branch"]
        calls.append({"tool": "git.create_branch", "status": "ok", "duration_seconds": round(time.monotonic() - t0, 3), "detail": f"{state.branch} ({'created' if res.get('created', True) else 'reused'})"})
        self._ev(state, "branch_created", {"branch": state.branch, "created": res.get("created", True)})
        return f"Branch ready: {state.branch}"

    def _step_code(self, state: RunState, coder: CoderAgent, tool_calls: list | None = None) -> str:
        calls = tool_calls if tool_calls is not None else []
        t0 = time.monotonic()
        res = coder.apply(CoderTask(state.workspace, 0, None, Plan(**state.plan)))
        calls.append({"tool": "fs.apply_edits", "status": "ok", "duration_seconds": round(time.monotonic() - t0, 3), "detail": f"{len(res.files)} file(s): {', '.join(res.files)}"})
        self._ev(state, "code_applied", {"summary": res.summary, "files": res.files})
        return f"Edited {', '.join(res.files)}: {res.summary[:80]}"

    def _recorded_tests(self, state: RunState, attempt: int):
        res = self.run_tests(state.workspace, attempt, state.run_id)
        rec = {
            "seq": len(state.test_runs),
            "attempt": attempt,
            "status": res.status,
            "exit_code": res.exit_code,
            "tests": res.tests,
            "duration_seconds": res.duration_seconds,
            "timed_out": res.timed_out,
            "oom_killed": res.oom_killed,
            "reason": res.reason,
            "container": res.container_name,
            "output_tail": res.output[-4000:],
        }
        state.test_runs.append(rec)
        self._save(state)
        self._ev(state, "tests_finished", {k: rec[k] for k in ("seq", "attempt", "status", "exit_code", "tests", "duration_seconds")})
        return res

    def _validate(self, state: RunState, coder, debugger, tool_calls: list | None = None) -> str:
        calls = tool_calls if tool_calls is not None else []
        before_runs = len(state.test_runs)
        outcome = run_validation_loop(
            workspace=state.workspace,
            coder=coder,
            debugger=debugger,
            run_tests=lambda attempt: self._recorded_tests(state, attempt),
            plan=Plan(**state.plan),
            max_retries=self.max_retries,
            on_event=lambda e: self._ev(state, f"loop_{e['type']}", {k: v for k, v in e.items() if k != "type"}),
        )
        state.retries_used += outcome.retries_used
        for r in state.test_runs[before_runs:]:
            calls.append({"tool": "docker.run_tests", "status": r["status"], "duration_seconds": r["duration_seconds"], "detail": f"attempt={r['attempt']} exit={r['exit_code']} tests={r['tests']}"})
        for attempt in outcome.attempts:
            if attempt.diagnosis is not None:
                d = attempt.diagnosis
                state.diagnoses.append({
                    "category": d.category,
                    "root_cause": d.root_cause,
                    "instructions": d.instructions,
                    "files": d.files_to_inspect,
                    "used_llm": d.used_llm,
                    "repeated": d.repeated_failure,
                })
        status = LOOP_TO_STATUS[outcome.status]
        if status:
            raise StageFailure(status, f"validation loop ended: {outcome.status}")
        last = state.test_runs[-1]
        return f"Docker tests passed ({last['tests']}) after {outcome.retries_used} debug retr{'y' if outcome.retries_used == 1 else 'ies'}"

    def _step_review(self, state: RunState, coder, debugger, reviewer, tool_calls: list | None = None) -> str:
        calls = tool_calls if tool_calls is not None else []
        plan = Plan(**state.plan)
        for rnd in range(self.max_review_rounds + 1):
            t0 = time.monotonic()
            diff = get_git_diff(state.workspace)
            last = state.test_runs[-1]
            report = reviewer.review(
                state.workspace,
                state.issue["title"],
                state.issue["body"],
                plan,
                diff,
                {"status": last["status"], "exit_code": last["exit_code"], "tests": last["tests"]},
                last["output_tail"],
            )
            state.diff = diff
            state.review = report.to_dict()
            state.review_rounds = rnd
            state.reviewed_hash = workspace_fingerprint(state.workspace)
            calls.append({"tool": "reviewer.review", "status": "approved" if report.approved else "rejected", "duration_seconds": round(time.monotonic() - t0, 3), "detail": f"round {rnd + 1}: {report.review_summary[:80]}"})
            self._ev(state, "review_finished", {
                "approved": report.approved,
                "round": rnd,
                "issues": report.issues_found,
                "security": report.security_concerns,
                "missing_tests": report.missing_tests,
            })
            self._save(state)
            if report.approved:
                return f"Approved in round {rnd + 1} ({len(diff['files'])} files, {diff['changed_lines']} changed lines)"
            if rnd == self.max_review_rounds:
                raise StageFailure("review_rejected", "the Reviewer rejected the change")
            feedback = "; ".join([*report.issues_found, *report.security_concerns, *report.missing_tests])[:1500]
            diag = Diagnosis("review_feedback", "The independent Reviewer rejected the change.", f"Address the review: {feedback}", [], "review", False, False)
            res = coder.apply(CoderTask(state.workspace, 100 + rnd, diag, plan, test_output=last["output_tail"]))
            calls.append({"tool": "coder.rework", "status": "ok", "duration_seconds": 0.0, "detail": f"edited {', '.join(res.files)}"})
            self._ev(state, "rework_applied", {"files": res.files})
            self._validate(state, coder, debugger, calls)
        return "Review finished"

    @staticmethod
    def _input_summary(state: RunState, step: str) -> str:
        if step == "acquire":
            return f"Repo {state.owner}/{state.repo}, issue #{state.issue_number}"
        if step == "analyze":
            return f"Workspace at {state.default_branch}@{state.head_commit[:8]}"
        if step == "plan":
            return f"Issue #{state.issue_number}: {state.issue.get('title', '')[:80]}"
        if step == "branch":
            return f"Base branch {state.default_branch}"
        if step == "code":
            return f"Plan covering {len(state.plan.get('relevant_files', []))} relevant file(s)"
        if step == "validate":
            return f"Branch {state.branch or state.default_branch}"
        if step == "review":
            last = state.test_runs[-1] if state.test_runs else {}
            return f"Test status={last.get('status', 'n/a')}"
        return step

    def run_step(self, run_id: str, step: str) -> str:
        """Execute a single workflow step, persist state, and return the resulting run status."""
        state = self.load(run_id)
        if not state.started_at:
            state.started_at = _utc_now()
        if state.status in ("queued", "running"):
            state.status = "running"
        state.phase = step

        planner, coder, debugger, reviewer, meter = self._agents(state)
        before_in, before_out, before_calls = meter.input_tokens, meter.output_tokens, meter.calls
        before_unreported = meter.unreported_calls
        tool_calls: list = []
        stage_rec = {
            "seq": len(state.stages),
            "step": step,
            "agent": STAGE_AGENTS.get(step, "Supervisor"),
            "status": "running",
            "attempt": 1 + sum(1 for st in state.stages if st.get("step") == step),
            "started_at": _utc_now(),
            "finished_at": "",
            "duration_seconds": None,
            "input_summary": self._input_summary(state, step),
            "output_summary": "",
            "tool_calls": tool_calls,
            "tokens": {"input": 0, "output": 0, "calls": 0, "complete": True},
            "error": "",
        }
        state.stages.append(stage_rec)
        self._ev(state, "stage_started", {"step": step, "agent": stage_rec["agent"], "attempt": stage_rec["attempt"]})
        self._save(state)

        try:
            if step == "acquire":
                stage_rec["output_summary"] = self._step_acquire(state, tool_calls)
            elif step == "analyze":
                stage_rec["output_summary"] = self._step_analyze(state, tool_calls)
            elif step == "plan":
                stage_rec["output_summary"] = self._step_plan(state, planner, tool_calls)
            elif step == "branch":
                stage_rec["output_summary"] = self._step_branch(state, tool_calls)
            elif step == "code":
                stage_rec["output_summary"] = self._step_code(state, coder, tool_calls)
            elif step == "validate":
                stage_rec["output_summary"] = self._validate(state, coder, debugger, tool_calls)
            elif step == "review":
                stage_rec["output_summary"] = self._step_review(state, coder, debugger, reviewer, tool_calls)
                state.status = "awaiting_approval"
                state.phase = "approval"
                stage_rec["status"] = "completed"
                self._ev(state, "awaiting_approval", {"files": [f["path"] for f in state.diff["files"]], "branch": state.branch})
            else:
                raise ValueError(f"unknown step {step}")
            if stage_rec["status"] == "running":
                stage_rec["status"] = "completed"
        except StageFailure as failure:
            state.status = failure.status
            state.error = failure.message
            stage_rec["status"] = "stopped"
            stage_rec["error"] = failure.message
            self._ev(state, "run_stopped", {"status": failure.status, "reason": failure.message})
        except Exception as exc:
            logger.error("run %s failed in %s: %s", run_id, step, type(exc).__name__)
            state.status = "failed"
            state.error = self._safe(f"{type(exc).__name__}: {exc}")
            stage_rec["status"] = "failed"
            stage_rec["error"] = state.error
            self._ev(state, "run_failed", {"step": step, "error": state.error})
        finally:
            stage_rec["finished_at"] = _utc_now()
            stage_rec["duration_seconds"] = _elapsed(stage_rec["started_at"], stage_rec["finished_at"])
            stage_rec["tokens"] = {
                "input": meter.input_tokens - before_in,
                "output": meter.output_tokens - before_out,
                "calls": meter.calls - before_calls,
                "complete": meter.unreported_calls == before_unreported,
            }
            state.tokens = {"input": meter.input_tokens, "output": meter.output_tokens, "complete": meter.complete}
            if state.status in TERMINAL:
                state.finished_at = stage_rec["finished_at"]
                state.duration_seconds = _elapsed(state.started_at, state.finished_at)
            self._ev(state, "stage_finished", {
                "step": step,
                "agent": stage_rec["agent"],
                "status": stage_rec["status"],
                "duration_seconds": stage_rec["duration_seconds"],
                "output_summary": stage_rec["output_summary"],
                "error": stage_rec["error"],
            })
            self._save(state)
        return state.status

    def _run_sequence(self, run_id: str, start_step: str = "acquire", *, thread_id: str | None = None) -> str:
        if self.workflow_engine == "langgraph":
            from app.orchestration.langgraph_graph import build_graph

            graph = build_graph(self, checkpointer=self._checkpointer, start_step=start_step)
            graph.invoke({"run_id": run_id}, config={"configurable": {"thread_id": thread_id or run_id}})
            return self.load(run_id).status

        status = "running"
        start_idx = STEPS.index(start_step) if start_step in STEPS else 0
        for step in STEPS[start_idx:]:
            status = self.run_step(run_id, step)
            if status != "running":
                break
        return status

    def execute(self, run_id: str) -> str:
        """Run the workflow up to the human approval gate."""
        state = self.load(run_id)
        if not state.started_at:
            state.started_at = _utc_now()
        state.workflow_engine = self.workflow_engine
        self._save(state)
        self._ev(state, "run_started", {"engine": self.workflow_engine})
        return self._run_sequence(run_id, "acquire", thread_id=run_id)

    @staticmethod
    def _resume_step(state: RunState) -> str:
        ws_ok = bool(state.workspace) and Path(state.workspace).is_dir() and (Path(state.workspace) / ".git").is_dir()
        if not ws_ok or not state.issue:
            return "acquire"
        if not state.project:
            return "analyze"
        if not state.plan:
            return "plan"
        if not state.branch or not branch_exists_local(state.workspace, state.branch):
            return "branch"
        diff = get_git_diff(state.workspace)
        if not diff.get("files"):
            return "code"
        if state.phase in ("validate", "review"):
            return state.phase
        return state.phase if state.phase in STEPS else "validate"

    def prepare_resume(self, run_id: str) -> str:
        """Validate resumability, reset error state, and return the earliest safe step."""
        with self._lock(run_id):
            state = self.load(run_id)
            if state.status not in RESUMABLE_STATUSES:
                raise ApprovalError(f"run is '{state.status}', which cannot be resumed")
            start_step = self._resume_step(state)
            if start_step == "acquire" and state.workspace:
                state.workspace = ""
            state.status = "running"
            state.error = ""
            state.finished_at = ""
            state.duration_seconds = None
            state.workflow_engine = self.workflow_engine
            self._save(state)
            self._ev(state, "run_resumed", {"from_step": start_step, "engine": self.workflow_engine})
            return start_step

    def resume_from(self, run_id: str, start_step: str) -> str:
        return self._run_sequence(run_id, start_step, thread_id=f"{run_id}-resume-{uuid.uuid4().hex[:6]}")

    def resume(self, run_id: str) -> str:
        """Resume a failed or stopped run from the earliest safe step."""
        start_step = self.prepare_resume(run_id)
        return self.resume_from(run_id, start_step)

    def reject(self, run_id: str, actor: str, reason: str = "") -> RunState:
        with self._lock(run_id):
            state = self.load(run_id)
            if state.status not in ("awaiting_approval", "publish_failed"):
                raise ApprovalError(f"run is '{state.status}', not awaiting approval")
            now = _utc_now()
            self.store.add_approval(run_id, "rejected", actor, reason, state.reviewed_hash)
            state.status = "rejected_by_user"
            state.finished_at = now
            state.duration_seconds = _elapsed(state.started_at, now)
            state.stages.append({
                "seq": len(state.stages),
                "step": "publish",
                "agent": STAGE_AGENTS["publish"],
                "status": "stopped",
                "attempt": 1,
                "started_at": now,
                "finished_at": now,
                "duration_seconds": 0.0,
                "input_summary": f"Human decision by {actor}",
                "output_summary": f"Rejected{f': {reason}' if reason else ''}",
                "tool_calls": [],
                "tokens": {"input": 0, "output": 0, "calls": 0, "complete": True},
                "error": "",
            })
            self._ev(state, "rejected_by_user", {"actor": actor, "reason": reason})
            self._save(state)
            return state

    def approve(self, run_id: str, actor: str) -> RunState:
        """Commit, push the branch, and open a PR after re-verifying tests, review, and workspace hash."""
        with self._lock(run_id):
            state = self.load(run_id)
            if state.status not in ("awaiting_approval", "publish_failed"):
                raise ApprovalError(f"run is '{state.status}', not awaiting approval")
            last = state.test_runs[-1] if state.test_runs else {}
            if last.get("status") != "passed" or last.get("exit_code") != 0:
                raise ApprovalError("tests have not passed; refusing to publish")
            if not state.review.get("approved"):
                raise ApprovalError("the Reviewer did not approve; refusing to publish")
            if not state.reviewed_hash or workspace_fingerprint(state.workspace) != state.reviewed_hash:
                raise ApprovalError("the workspace changed after review; refusing to publish unreviewed code")

            self.store.add_approval(run_id, "approved", actor, "", state.reviewed_hash)
            self._ev(state, "approved_by_user", {"actor": actor})
            started_at = _utc_now()
            tool_calls: list = []
            stage_rec = {
                "seq": len(state.stages),
                "step": "publish",
                "agent": STAGE_AGENTS["publish"],
                "status": "running",
                "attempt": 1 + sum(1 for st in state.stages if st.get("step") == "publish"),
                "started_at": started_at,
                "finished_at": "",
                "duration_seconds": None,
                "input_summary": f"Approved by {actor}; branch {state.branch}",
                "output_summary": "",
                "tool_calls": tool_calls,
                "tokens": {"input": 0, "output": 0, "calls": 0, "complete": True},
                "error": "",
            }
            state.stages.append(stage_rec)
            try:
                if not state.commit_sha:
                    t0 = time.monotonic()
                    stage_changes(state.workspace, [f["path"] for f in state.diff["files"]])
                    title = state.issue["title"]
                    commit_msg = f"fix: {title}\n\nResolves #{state.issue_number}\n\nGenerated by DevPilot (run {run_id}); approved by {actor}."
                    state.commit_sha = commit_changes(state.workspace, commit_msg)["sha"]
                    tool_calls.append({"tool": "git.commit", "status": "ok", "duration_seconds": round(time.monotonic() - t0, 3), "detail": state.commit_sha[:8]})
                    self._ev(state, "committed", {"sha": state.commit_sha})

                t1 = time.monotonic()
                self.push(state.workspace, state.branch, token=self.token or None)
                tool_calls.append({"tool": "git.push_branch", "status": "ok", "duration_seconds": round(time.monotonic() - t1, 3), "detail": state.branch})
                self._ev(state, "branch_pushed", {"branch": state.branch})

                t2 = time.monotonic()
                pr = create_pull_request(
                    self.github,
                    state.owner,
                    state.repo,
                    title=f"DevPilot: {state.issue['title']}"[:120],
                    body=self._pr_body(state, actor),
                    head=state.branch,
                    base=state.default_branch,
                )
                tool_calls.append({"tool": "github.create_pull_request", "status": "ok", "duration_seconds": round(time.monotonic() - t2, 3), "detail": f"PR #{pr['number']}"})
                state.pr = pr
                self.store.add_pull_request(run_id, pr["number"], pr["html_url"], state.branch)
                state.status = "completed"
                state.error = ""
                stage_rec["status"] = "completed"
                stage_rec["output_summary"] = f"Opened PR #{pr['number']}"
                self._ev(state, "pull_request_created", {"url": pr["html_url"], "number": pr["number"], "created": pr["created"]})
            except Exception as exc:
                state.status = "publish_failed"
                state.error = self._safe(f"{type(exc).__name__}: {exc}")
                stage_rec["status"] = "failed"
                stage_rec["error"] = state.error
                self._ev(state, "publish_failed", {"error": state.error})
            finally:
                stage_rec["finished_at"] = _utc_now()
                stage_rec["duration_seconds"] = _elapsed(started_at, stage_rec["finished_at"])
                if state.status in TERMINAL:
                    state.finished_at = stage_rec["finished_at"]
                    state.duration_seconds = _elapsed(state.started_at, state.finished_at)
            self._save(state)
            return state

    @staticmethod
    def _pr_body(state: RunState, actor: str) -> str:
        last = state.test_runs[-1]
        plan = state.plan
        review = state.review
        return "\n".join([
            f"Resolves #{state.issue_number}",
            "",
            "## Summary",
            plan.get("issue_summary", ""),
            "",
            "## Root cause",
            plan.get("root_cause", ""),
            "",
            "## Changes",
            *[f"- `{f['path']}` ({f['status']}, +{f['additions']}/-{f['deletions']})" for f in state.diff["files"]],
            "",
            "## Verification",
            f"- Tests (sandboxed Docker run): **{last['status']}**, counts: {last['tests']}",
            f"- Retries used: {state.retries_used}",
            f"- Independent review: {'approved' if review.get('approved') else 'rejected'} - {review.get('review_summary', '')}",
            "",
            f"_Generated by DevPilot (run `{state.run_id}`). Human-approved by {actor} before this PR was opened._",
        ])
