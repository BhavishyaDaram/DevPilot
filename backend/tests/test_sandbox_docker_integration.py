"""REAL Docker tests. Skipped unless the daemon and the prebuilt image exist.

  docker build -t devpilot-python-sandbox:3.11 -f infra/docker/python-sandbox.Dockerfile infra/docker
  cd backend && python3 -m unittest tests.test_sandbox_docker_integration -v

Each probe is a tiny pytest suite that runs INSIDE the container and asserts the
isolation property from the container's point of view.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.sandbox.docker_manager import DockerManager, SandboxUnavailable
from app.sandbox.policies import DEFAULT_IMAGE, SandboxPolicy
from app.tools.test_runner import execute_tests
from tests.helpers import write


def docker_ready() -> bool:
    try:
        m = DockerManager()
        m.check_available()
        return m.image_exists(DEFAULT_IMAGE)
    except (SandboxUnavailable, OSError):
        return False


@unittest.skipUnless(docker_ready(), "Docker daemon or devpilot-python-sandbox:3.11 image not available")
class RealSandboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "ws"
        self.m = DockerManager()

    def tearDown(self):
        self.tmp.cleanup()

    def run_suite(self, test_src, policy=None, attempt=0):
        write(self.ws, "pytest.ini", "[pytest]\n")
        write(self.ws, "tests/test_probe.py", test_src)
        return execute_tests(self.m, self.ws, "itest", attempt, policy=policy, framework="pytest")

    def test_passing_and_failing_suites_report_real_exit_codes(self):
        r = self.run_suite("def test_ok():\n    assert True\n")
        self.assertEqual((r.status, r.exit_code), ("passed", 0), r.output)
        (self.ws / "tests/test_probe.py").write_text("def test_bad():\n    assert 1 == 2\n")
        r = execute_tests(self.m, self.ws, "itest", 1, framework="pytest")
        self.assertEqual((r.status, r.exit_code), ("failed", 1))
        self.assertIn("assert 1 == 2", r.output)

    def test_isolation_properties_from_inside_the_container(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "ghp_should_never_leak"}):
            r = self.run_suite(
                "import os, socket\n"
                "def test_non_root():\n    assert os.getuid() == 10001\n"
                "def test_no_network():\n"
                "    try:\n        socket.create_connection(('1.1.1.1', 53), timeout=2)\n"
                "    except OSError:\n        return\n    raise AssertionError('network reachable')\n"
                "def test_rootfs_read_only():\n"
                "    try:\n        open('/usr/devpilot_probe', 'w')\n    except OSError:\n        return\n"
                "    raise AssertionError('rootfs writable')\n"
                "def test_no_docker_socket():\n    assert not os.path.exists('/var/run/docker.sock')\n"
                "def test_no_host_secrets():\n    assert 'GITHUB_TOKEN' not in os.environ\n")
        self.assertEqual(r.status, "passed", r.output)
        self.assertEqual(r.tests["passed"], 5)

    def test_host_workspace_is_not_modified_by_tests(self):
        r = self.run_suite("def test_w():\n    open('/workspace/created_by_test.txt', 'w').write('x')\n"
                           "    open('/workspace/pytest.ini', 'w').write('TAMPERED')\n")
        self.assertEqual(r.status, "passed", r.output)
        self.assertFalse((self.ws / "created_by_test.txt").exists())
        self.assertEqual((self.ws / "pytest.ini").read_text(), "[pytest]\n")

    def test_timeout_kills_and_removes_container(self):
        r = self.run_suite("import time\ndef test_hang():\n    time.sleep(60)\n", SandboxPolicy(timeout_seconds=3))
        self.assertEqual(r.status, "timeout")
        ps = subprocess.run(["docker", "ps", "-a", "--filter", f"name={r.container_name}", "-q"],
                            capture_output=True, text=True)
        self.assertEqual(ps.stdout.strip(), "")

    def test_memory_limit_enforced(self):
        r = self.run_suite("def test_mem():\n    b = bytearray(400 * 1024 * 1024)\n    b[::4096] = b'x' * len(b[::4096])\n",
                           SandboxPolicy(memory="64m"))
        self.assertIn(r.status, ("oom", "error", "failed"), r.output)
        self.assertNotEqual(r.status, "passed")


if __name__ == "__main__":
    unittest.main()
