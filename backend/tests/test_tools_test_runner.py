import tempfile
import unittest
from pathlib import Path

from app.sandbox.docker_manager import DockerManager
from app.tools.base import ToolError
from app.tools.test_runner import (build_test_command, collect_test_results, detect_test_framework,
                                   execute_tests, get_test_logs)
from tests.fake_docker import FAIL, FakeDocker
from tests.helpers import make_python_repo, write


class TestRunnerToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_python_repo(Path(self.tmp.name) / "repo")

    def tearDown(self):
        self.tmp.cleanup()

    def test_detect_and_unsupported(self):
        self.assertEqual(detect_test_framework(self.root), "pytest")
        write(self.root.parent / "other", "notes.txt", "x")
        with self.assertRaises(ToolError) as cm:
            detect_test_framework(self.root.parent / "other")
        self.assertEqual(cm.exception.code, "unsupported_framework")

    def test_command_is_fixed_argv_with_validated_paths(self):
        cmd = build_test_command("pytest", self.root, ["tests/test_validators.py"])
        self.assertEqual(cmd[:3], ["python", "-m", "pytest"])
        self.assertEqual(cmd[-1], "tests/test_validators.py")

    def test_malicious_paths_rejected(self):
        for p in ["--rootdir=/", "-x", "../etc", "/etc/passwd", "missing.py", "x\x00"]:
            with self.subTest(p=p), self.assertRaises(ToolError):
                build_test_command("pytest", self.root, [p])
        with self.assertRaises(ToolError):
            build_test_command("bash", self.root)

    def test_execute_collect_logs(self):
        r = execute_tests(DockerManager(FakeDocker(lambda s, a: FAIL)), self.root, "r1", 2)
        self.assertEqual(r.status, "failed")
        self.assertEqual(collect_test_results(r)["exit_code"], 1)
        self.assertIn("assert 1 == 2", get_test_logs(r))
        self.assertTrue(get_test_logs(r, max_chars=10).startswith("[...truncated"))
        self.assertIn("-2-", r.container_name)

    def test_nested_unittest_project_uses_subdir_discovery(self):
        nested = self.root.parent / "nested_repo"
        write(nested, "README.md", "# nested\n")
        write(nested, "devpilot-demo/shop/validators.py", "def ok():\n    return True\n")
        write(nested, "devpilot-demo/tests/test_validators.py", "import unittest\nfrom shop.validators import ok\n")
        self.assertEqual(detect_test_framework(nested), "unittest")
        cmd = build_test_command("unittest", nested)
        self.assertEqual(cmd, ["python", "-m", "unittest", "discover", "-s", "devpilot-demo", "-t", "devpilot-demo", "-v"])


if __name__ == "__main__":
    unittest.main()
