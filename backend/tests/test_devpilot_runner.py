import json
import unittest
from pathlib import Path

from app.evaluation.benchmark import load_manifest, load_tasks
from app.evaluation.devpilot_runner import DevPilotRunner
from app.evaluation.harness import run_benchmark
from app.sandbox.execution import SandboxResult
from tests.test_agents_pipeline import ScriptedLLM

ROOT = Path(__file__).resolve().parents[2] / "benchmarks"
T1 = [t for t in load_tasks(ROOT) if t.id == "t01_email_validation"]
PLAN = {"issue_summary": "validate_email accepts bad input", "root_cause": "always returns True after splitting", "relevant_files": ["accounts/validators.py"],
        "proposed_changes": [{"file": "accounts/validators.py", "description": "validate parts"}, {"file": "tests/test_parts.py", "description": "test"}],
        "test_strategy": "unit", "risks": [], "acceptance_criteria": ["'user@' rejected"]}
FIX = {"op": "edit", "path": "accounts/validators.py", "old_str": "    return True\n",
       "new_str": '    if not local or not domain:\n        return False\n    return "." in domain and not domain.startswith(".") and not domain.endswith(".")\n'}
TEST = {"op": "create", "path": "tests/test_parts.py", "content": "def test_parts():\n    pass\n"}
OK = {"approved": True, "issues_found": [], "security_concerns": [], "missing_tests": [], "review_summary": "ok"}
DIAG = {"root_cause": "r", "instructions": "i", "files_to_inspect": []}


def sim_tests(ws, attempt, run_id):
    fixed = "if not local or not domain" in (Path(ws) / "accounts/validators.py").read_text()
    return SandboxResult("passed" if fixed else "failed", 0 if fixed else 1, "OK" if fixed else "FAIL: test\nAssertionError",
                         tests={"passed": 1 if fixed else 0, "failed": 0 if fixed else 1, "errors": 0, "total": 1})


class PassAll:
    name, isolation = "fake", "fake"

    def run(self, ws, command):
        return SandboxResult("passed", 0, tests={"passed": 3, "failed": 0, "errors": 0, "total": 3})


class RunnerTests(unittest.TestCase):
    def test_first_attempt_success_is_measured_not_assumed(self):
        llm = ScriptedLLM(planner=[PLAN], coder=[{"summary": "fix", "edits": [FIX, TEST]}], reviewer=[OK])
        res = run_benchmark(DevPilotRunner(llm, sim_tests), T1, PassAll(), has_reviewer=True)[0]
        self.assertEqual((res.retries_used, res.reviewer_approved, res.resolved), (0, True, True))
        self.assertEqual((res.input_tokens, res.output_tokens), (300, 150))
        self.assertEqual(sorted(res.changed_files), ["accounts/validators.py", "tests/test_parts.py"])
        self.assertEqual(res.unrelated_files, [])

    def test_retry_is_counted(self):
        llm = ScriptedLLM(planner=[PLAN], coder=[{"summary": "tests only", "edits": [TEST]}, {"summary": "fix", "edits": [FIX]}], debugger=[DIAG], reviewer=[OK])
        res = run_benchmark(DevPilotRunner(llm, sim_tests), T1, PassAll(), has_reviewer=True)[0]
        self.assertEqual((res.retries_used, res.resolved), (1, True))

    def test_failed_loop_is_unresolved_and_reviewer_not_consulted(self):
        edits = [{"summary": "x", "edits": [{"op": "create", "path": f"tests/e{i}.py", "content": "x=1\n"}]} for i in range(4)]
        llm = ScriptedLLM(planner=[PLAN], coder=edits, debugger=[DIAG] * 3)
        res = run_benchmark(DevPilotRunner(llm, sim_tests), T1, PassAll(), has_reviewer=True)[0]
        self.assertEqual((res.retries_used, res.reviewer_approved, res.resolved), (3, False, False))

    def test_sandbox_failures_are_counted(self):
        llm = ScriptedLLM(planner=[PLAN], coder=[{"summary": "fix", "edits": [FIX, TEST]}])
        broken = lambda ws, a, r: SandboxResult("sandbox_error", None, reason="docker down")
        res = run_benchmark(DevPilotRunner(llm, broken), T1, PassAll(), has_reviewer=True)[0]
        self.assertTrue(res.sandbox_failed)
        self.assertFalse(res.resolved)

    def test_agent_never_sees_hidden_material(self):
        llm = ScriptedLLM(planner=[PLAN], coder=[{"summary": "fix", "edits": [FIX, TEST]}], reviewer=[OK])
        run_benchmark(DevPilotRunner(llm, sim_tests), T1, PassAll(), has_reviewer=True)
        every = json.dumps([*llm.prompts.values()])
        self.assertNotIn("DEVPILOT-HIDDEN-CANARY", every)
        self.assertNotIn("reference.patch", every)

    def test_cli_refuses_host_executor_for_agent_output(self):
        from app.evaluation import cli
        self.assertEqual(cli.main(["run", "--runner", "agent", "--executor", "host-trusted"]), 2)


if __name__ == "__main__":
    unittest.main()
