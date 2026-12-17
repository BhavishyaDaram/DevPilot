"""Loop + debugger + sandbox + tool layer + real files, against a SIMULATED docker daemon
(FakeDocker inspects the mounted scratch copy to decide pass/fail). Proves wiring and
isolation behaviour; it does NOT prove real container isolation (see test_sandbox_docker_integration)."""
import json
import tempfile
import unittest
from pathlib import Path

from app.agents.debugger import DebuggerAgent
from app.orchestration.debug_loop import run_validation_loop
from app.sandbox.docker_manager import DockerManager, RunOutput
from app.tools.test_runner import execute_tests
from tests.fake_docker import FakeDocker
from tests.helpers import make_python_repo, write
from tests.test_debugger import FakeLLM

FIXED = 'def validate_email(email: str) -> bool:\n    if not email:\n        return False\n    return "@" in email\n'


def daemon(scratch, argv):
    code = (Path(scratch) / "app" / "validators.py").read_text()
    if "if not email" in code:
        return RunOutput(0, "1 passed in 0.01s\n")
    return RunOutput(1, "FAILED tests/test_validators.py::test_empty - AssertionError\nE   assert False\n1 failed in 0.01s\n")


class Coder:
    def __init__(self, ws):
        self.ws, self.calls = ws, 0

    def apply(self, task):
        self.calls += 1
        write(Path(self.ws), "app/validators.py", FIXED)


class LoopIntegrationTests(unittest.TestCase):
    def test_fail_then_fix_then_pass_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = make_python_repo(Path(tmp) / "repo")
            fake = FakeDocker(daemon)
            llm = FakeLLM(json.dumps({"root_cause": "no empty check", "instructions": "return False when empty",
                                      "files_to_inspect": ["app/validators.py"]}))
            coder = Coder(ws)
            out = run_validation_loop(
                workspace=ws, coder=coder, debugger=DebuggerAgent(llm),
                run_tests=lambda a: execute_tests(DockerManager(fake), ws, "run1", a, framework="pytest"))
            self.assertEqual((out.status, out.retries_used, coder.calls), ("ready_for_review", 1, 1))
            self.assertEqual([a.result.status for a in out.attempts], ["failed", "passed"])
            self.assertEqual([a.result.exit_code for a in out.attempts], [1, 0])
            self.assertEqual(out.attempts[0].diagnosis.files_to_inspect, ["app/validators.py"])
            self.assertEqual(len(fake.runs()), 2)
            for run in fake.runs():
                self.assertEqual(run[run.index("--network") + 1], "none")
                self.assertNotIn(str(ws), " ".join(run))      # the real workspace is never mounted
            self.assertEqual(len(fake.removed), 2)

    def test_unfixable_bug_stops_after_exactly_three_retries(self):
        class Useless:
            def __init__(self, ws):
                self.ws, self.n = ws, 0

            def apply(self, task):
                self.n += 1
                write(Path(self.ws), "notes.txt", f"attempt {self.n}\n")   # changes files, never fixes
        with tempfile.TemporaryDirectory() as tmp:
            ws = make_python_repo(Path(tmp) / "repo")
            fake = FakeDocker(daemon)
            coder = Useless(ws)
            out = run_validation_loop(
                workspace=ws, coder=coder, debugger=DebuggerAgent(FakeLLM("garbage")),
                run_tests=lambda a: execute_tests(DockerManager(fake), ws, "run2", a, framework="pytest"))
            self.assertEqual((out.status, out.retries_used, coder.n, len(fake.runs())), ("retries_exhausted", 3, 3, 4))
            self.assertEqual(out.final_result.status, "failed")
            self.assertTrue(out.attempts[1].diagnosis.repeated_failure or out.attempts[2].diagnosis.repeated_failure)

    def test_docker_missing_means_nothing_runs(self):
        def missing(argv, timeout, max_bytes):
            from app.sandbox.docker_manager import SandboxUnavailable
            raise SandboxUnavailable("docker executable not found")
        with tempfile.TemporaryDirectory() as tmp:
            ws = make_python_repo(Path(tmp) / "repo")
            coder = Coder(ws)
            out = run_validation_loop(workspace=ws, coder=coder, debugger=DebuggerAgent(FakeLLM("{}")),
                                      run_tests=lambda a: execute_tests(DockerManager(missing), ws, "r", a, framework="pytest"))
            self.assertEqual((out.status, coder.calls), ("sandbox_error", 0))


if __name__ == "__main__":
    unittest.main()
