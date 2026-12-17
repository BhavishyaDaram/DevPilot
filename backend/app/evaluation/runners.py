"""Agent runner interface plus honest baselines and a real token meter."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.evaluation.benchmark import Task, apply_reference_patch
from app.services.llm.base import LLMProvider, LLMResult


@dataclass(frozen=True)
class RunnerInput:
    task_id: str
    issue_title: str
    issue_body: str
    workspace: Path  # a private copy of sample_repos/<id>; contains no hidden tests or patches


@dataclass
class AgentRunRecord:
    """What the agent run reports. None means 'not measured / not applicable' - never a guess."""
    retries_used: int | None = None
    reviewer_approved: bool | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    sandbox_violations: list = field(default_factory=list)
    sandbox_failures: int = 0
    notes: str = ""


class AgentRunner(Protocol):
    name: str
    kind: str          # "baseline" or "agent"
    description: str

    def run(self, inp: RunnerInput) -> AgentRunRecord: ...


class NoopRunner:
    """Changes nothing. Every task must stay unresolved; guards against a benchmark that passes by itself."""
    name, kind = "noop", "baseline"
    description = "Does nothing. Lower bound / sanity check; every task must remain unresolved."

    def run(self, inp: RunnerInput) -> AgentRunRecord:
        return AgentRunRecord(notes="no changes made")


class OracleRunner:
    """Applies the reference patch. Upper bound / benchmark validity check - NOT an agent result."""
    name, kind = "oracle-reference-patch", "baseline"
    description = "Applies the private reference patch. Proves the tasks are solvable and the harness scores a correct fix as correct. Not agent performance."

    def __init__(self, tasks: list[Task]):
        self._tasks = {t.id: t for t in tasks}

    def run(self, inp: RunnerInput) -> AgentRunRecord:
        apply_reference_patch(self._tasks[inp.task_id], inp.workspace)
        return AgentRunRecord(notes="reference patch applied")


class TokenMeter(LLMProvider):
    """Wrap any LLMProvider to count real token usage. Totals are only 'complete' if EVERY call reported usage."""

    def __init__(self, inner: LLMProvider):
        self._inner = inner
        self.input_tokens = self.output_tokens = self.calls = self.unreported_calls = 0

    def generate(self, prompt: str, system: str | None = None) -> LLMResult:
        res = self._inner.generate(prompt, system)
        self.calls += 1
        if res.input_tokens is None or res.output_tokens is None:
            self.unreported_calls += 1
        self.input_tokens += res.input_tokens or 0
        self.output_tokens += res.output_tokens or 0
        return res

    @property
    def complete(self) -> bool:
        return self.unreported_calls == 0

    def usage(self) -> tuple[int | None, int | None]:
        return (self.input_tokens, self.output_tokens) if self.complete else (None, None)
