import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.sandbox.docker_manager import DockerManager, RunOutput, SandboxUnavailable
from app.sandbox.execution import execute_in_sandbox, parse_test_counts, workspace_fingerprint
from app.sandbox.policies import SandboxPolicy
from tests.fake_docker import FAIL, PASS, FakeDocker
from tests.helpers import write

PYTEST_CMD = ["python", "-m", "pytest"]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "ws"
        write(self.ws, "app.py", "x = 1\n")
        write(self.ws, "tests/test_app.py", "def test_a():\n    assert True\n")
        write(self.ws, ".git/config", "[core]\n")
        write(self.ws, "node_modules/m/index.js", "//")

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, fake, framework="pytest", **kw):
        return execute_in_sandbox(DockerManager(fake), self.ws, PYTEST_CMD, framework, run_id="r1", **kw)


class ClassificationTests(Base):
    def check(self, out, status, exit_code, framework="pytest", oom=False):
        fake = FakeDocker(lambda s, a: out, oom=oom)
        r = self.run_with(fake, framework)
        self.assertEqual((r.status, r.exit_code), (status, exit_code), r.reason)
        self.assertEqual(fake.removed, [r.container_name])  # container always removed
        return r

    def test_passed_real_exit_code_and_counts(self):
        r = self.check(PASS, "passed", 0)
        self.assertEqual(r.tests["passed"], 3)
        self.assertIn("3 passed", r.stdout)

    def test_exit_zero_without_confirmed_tests_is_not_passed(self):
        self.check(RunOutput(0, ""), "unverified", 0)

    def test_no_tests(self):
        self.check(RunOutput(5, "no tests ran in 0.01s"), "no_tests", 5)

    def test_failed_keeps_logs(self):
        r = self.check(FAIL, "failed", 1)
        self.assertEqual((r.tests["failed"], r.tests["passed"]), (1, 2))
        self.assertIn("assert 1 == 2", r.stdout)

    def test_interrupted_is_error(self):
        self.check(RunOutput(2, "Interrupted: 1 error during collection"), "error", 2)

    def test_timeout(self):
        r = self.check(RunOutput(-9, "partial", timed_out=True), "timeout", None)
        self.assertTrue(r.timed_out)

    def test_oom(self):
        r = self.check(RunOutput(137, ""), "oom", 137, oom=True)
        self.assertTrue(r.oom_killed)

    def test_docker_level_exit_codes_are_sandbox_errors(self):
        for rc in (125, 126, 127):
            with self.subTest(rc=rc):
                self.check(RunOutput(rc, "", "docker: error"), "sandbox_error", rc)

    def test_unittest_variants(self):
        self.check(RunOutput(0, "", "Ran 3 tests in 0.001s\n\nOK\n"), "passed", 0, "unittest")
        self.check(RunOutput(0, "", "Ran 0 tests in 0.000s\n\nOK\n"), "no_tests", 0, "unittest")
        r = self.check(RunOutput(1, "", "Ran 3 tests in 0.1s\n\nFAILED (failures=1)\n"), "failed", 1, "unittest")
        self.assertEqual((r.tests["failed"], r.tests["passed"]), (1, 2))

    def test_truncation_flag(self):
        r = self.check(RunOutput(0, "3 passed in 1s", dropped_bytes=999), "passed", 0)
        self.assertTrue(r.output_truncated)

    def test_parse_counts(self):
        self.assertEqual(parse_test_counts("2 failed, 5 passed, 1 skipped in 1s", "pytest")["total"], 8)
        self.assertEqual(parse_test_counts("1 error in 0.1s", "pytest")["errors"], 1)


class IsolationTests(Base):
    def test_no_host_execution_and_no_fallback_when_docker_missing(self):
        def missing(argv, timeout, max_bytes):
            raise SandboxUnavailable("docker executable not found")
        with mock.patch("subprocess.Popen", side_effect=AssertionError("host process spawned")), \
             mock.patch("subprocess.run", side_effect=AssertionError("host process spawned")):
            r = self.run_with(missing)
        self.assertEqual(r.status, "sandbox_error")
        self.assertIn("not found", r.reason)

    def test_daemon_down_and_image_missing_never_run(self):
        for fake in (FakeDocker(available=False), FakeDocker(image=False)):
            with self.subTest(available=fake.available, image=fake.image):
                r = self.run_with(fake)
                self.assertEqual(r.status, "sandbox_error")
                self.assertEqual(fake.runs(), [])

    def test_policy_and_workspace_rejections(self):
        fake = FakeDocker()
        r = self.run_with(fake, policy=SandboxPolicy(image="ubuntu"))
        self.assertEqual((r.status, fake.calls), ("sandbox_error", []))
        sock = Path(self.tmp.name) / "docker.sock"
        sock.mkdir()
        r = execute_in_sandbox(DockerManager(fake), sock, PYTEST_CMD, "pytest", run_id="r")
        self.assertEqual(r.status, "sandbox_error")
        r = execute_in_sandbox(DockerManager(fake), self.ws / "missing", PYTEST_CMD, "pytest", run_id="r")
        self.assertEqual(r.status, "sandbox_error")

    def test_container_mounts_private_copy_and_tampering_cannot_reach_workspace(self):
        seen = {}

        def tamper(scratch, argv):
            seen["scratch"] = scratch
            seen["entries"] = sorted(os.listdir(scratch))
            (Path(scratch) / "app.py").write_text("x = 'TAMPERED'\n")
            (Path(scratch) / "created_by_test.txt").write_text("hi")
            return PASS

        before = workspace_fingerprint(self.ws)
        self.run_with(FakeDocker(tamper))
        self.assertNotEqual(Path(seen["scratch"]).resolve(), self.ws.resolve())
        self.assertNotIn(".git", seen["entries"])
        self.assertNotIn("node_modules", seen["entries"])
        self.assertEqual(workspace_fingerprint(self.ws), before)
        self.assertFalse((self.ws / "created_by_test.txt").exists())
        self.assertFalse(Path(seen["scratch"]).exists())  # scratch copy removed

    def test_symlink_to_host_file_is_not_followed_or_chmodded(self):
        secret = Path(self.tmp.name) / "secret.txt"
        secret.write_text("top secret")
        secret.chmod(0o600)
        os.symlink(secret, self.ws / "link_to_secret")
        seen = {}

        def probe(scratch, argv):
            p = Path(scratch) / "link_to_secret"
            seen["is_link"] = p.is_symlink()
            return PASS

        self.run_with(FakeDocker(probe))
        self.assertTrue(seen["is_link"])
        self.assertEqual(stat.S_IMODE(secret.stat().st_mode), 0o600)

    def test_container_removed_and_scratch_cleaned_when_runner_blows_up(self):
        def boom(scratch, argv):
            raise RuntimeError("daemon exploded")
        fake = FakeDocker(boom)
        r = self.run_with(fake)
        self.assertEqual(r.status, "sandbox_error")
        self.assertEqual(len(fake.removed), 1)
        self.assertFalse(Path(fake.scratch_dirs[0]).exists())

    def test_only_docker_commands_and_isolation_flags_on_every_run(self):
        fake = FakeDocker()
        self.run_with(fake)
        self.assertTrue(all(c[0] == "docker" for c in fake.calls))
        run = fake.runs()[0]
        for flag in ("--network", "--read-only", "--cap-drop", "--memory", "--pids-limit"):
            self.assertIn(flag, run)


class FingerprintTests(Base):
    def test_changes_with_content_ignores_git(self):
        a = workspace_fingerprint(self.ws)
        write(self.ws, ".git/config", "[core]\nchanged\n")
        self.assertEqual(workspace_fingerprint(self.ws), a)
        write(self.ws, "app.py", "x = 2\n")
        self.assertNotEqual(workspace_fingerprint(self.ws), a)


if __name__ == "__main__":
    unittest.main()
