import json
import tempfile
import unittest
from pathlib import Path

from app.agents.debugger import DebuggerAgent
from app.orchestration.debug_loop import run_validation_loop
from app.orchestration.routing import next_step
from app.sandbox.execution import SandboxResult
from tests.helpers import write
from tests.test_debugger import FakeLLM


def R(status, out="", rc=None):
    rc = {"passed": 0, "failed": 1}.get(status, rc)
    return SandboxResult(status, rc, stdout=out)


class ScriptedCoder:
    """Stand-in for the future Coder agent: edits the workspace each call (or not)."""
    def __init__(self, ws, change=True, raises=False):
        self.ws, self.change, self.raises, self.tasks = ws, change, raises, []

    def apply(self, task):
        self.tasks.append(task)
        if self.raises:
            raise RuntimeError("coder crashed")
        if self.change:
            write(Path(self.ws), "app.py", f"x = {len(self.tasks)}\n")


class LoopBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name)
        write(self.ws, "app.py", "x = 0\n")
        self.llm = FakeLLM(json.dumps({"root_cause": "rc", "instructions": "fix it"}))
        self.dbg = DebuggerAgent(self.llm)

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, results, coder=None, **kw):
        runs = []

        def run_tests(attempt):
            runs.append(attempt)
            return results[min(attempt, len(results) - 1)]
        coder = coder or ScriptedCoder(self.ws)
        events = []
        out = run_validation_loop(workspace=self.ws, coder=coder, debugger=self.dbg, run_tests=run_tests,
                                  on_event=events.append, **kw)
        return out, coder, runs, events


class RoutingTests(unittest.TestCase):
    def test_table(self):
        self.assertEqual(next_step("passed", 0), "review")
        self.assertEqual(next_step("sandbox_error", 0), "stop_sandbox_error")
        self.assertEqual(next_step("failed", 0, fixable_by_coder=False), "stop_environment")
        self.assertEqual(next_step("failed", 2), "debug")
        self.assertEqual(next_step("failed", 3), "stop_retries_exhausted")
        self.assertEqual(next_step("timeout", 1), "debug")


class LoopTests(LoopBase):
    def test_pass_first_try_no_debugger_no_coder(self):
        out, coder, runs, _ = self.go([R("passed")])
        self.assertEqual((out.status, out.retries_used, runs, coder.tasks, self.llm.prompts), ("ready_for_review", 0, [0], [], []))

    def test_fail_fail_pass_uses_new_evidence_each_retry(self):
        out, coder, runs, _ = self.go([R("failed", "E   assert 1 == 2"), R("failed", "E   KeyError: 'email'"), R("passed")])
        self.assertEqual((out.status, out.retries_used, runs), ("ready_for_review", 2, [0, 1, 2]))
        self.assertEqual(len(coder.tasks), 2)
        self.assertIn("assert 1 == 2", self.llm.prompts[0])
        self.assertIn("KeyError", self.llm.prompts[1])           # second diagnosis built from the NEW run
        self.assertEqual(coder.tasks[1].diagnosis.instructions, "fix it")
        self.assertEqual([a.attempt for a in out.attempts], [0, 1, 2])

    def test_retries_capped_at_three(self):
        out, coder, runs, _ = self.go([R("failed", f"E   KeyError: {i}") for i in range(10)])
        self.assertEqual((out.status, out.retries_used, runs), ("retries_exhausted", 3, [0, 1, 2, 3]))
        self.assertEqual(len(coder.tasks), 3)
        self.assertNotEqual(out.final_result.status, "passed")

    def test_environment_failure_stops_without_coder(self):
        out, coder, runs, _ = self.go([R("failed", "E   ModuleNotFoundError: No module named 'numpy'")])
        self.assertEqual((out.status, coder.tasks, self.llm.prompts), ("environment_failure", [], []))

    def test_sandbox_error_stops_without_debugger(self):
        out, coder, runs, _ = self.go([R("sandbox_error", rc=None)])
        self.assertEqual((out.status, coder.tasks, self.llm.prompts), ("sandbox_error", [], []))

    def test_no_progress_when_coder_changes_nothing(self):
        out, coder, runs, events = self.go([R("failed", "E   assert 1 == 2")], coder=ScriptedCoder(self.ws, change=False))
        self.assertEqual((out.status, runs), ("no_progress", [0]))  # tests were NOT rerun on identical code
        self.assertIn("no_progress", [e["type"] for e in events])

    def test_coder_exception_is_contained(self):
        out, *_ = self.go([R("failed", "E   assert 1 == 2")], coder=ScriptedCoder(self.ws, raises=True))
        self.assertEqual(out.status, "coder_error")

    def test_total_time_budget(self):
        ticks = iter(range(0, 10_000, 1000))
        out, coder, runs, _ = self.go([R("failed", "E   assert 1 == 2")], max_total_seconds=10, clock=lambda: next(ticks))
        self.assertEqual((out.status, coder.tasks), ("timeout", []))

    def test_timeout_status_is_retried_like_a_failure(self):
        out, coder, runs, _ = self.go([R("timeout", rc=None), R("passed")])
        self.assertEqual((out.status, runs), ("ready_for_review", [0, 1]))

    def test_events_emitted(self):
        _, _, _, events = self.go([R("failed", "E   assert 1 == 2"), R("passed")])
        self.assertEqual([e["type"] for e in events], ["tests_finished", "diagnosis", "tests_finished", "loop_finished"])


if __name__ == "__main__":
    unittest.main()
