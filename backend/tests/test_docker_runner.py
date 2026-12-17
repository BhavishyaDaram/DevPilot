"""Real subprocess tests of the bounded-capture runner (harmless fixed python snippets,
not repository code)."""
import sys
import time
import unittest

from app.sandbox.docker_manager import DockerManager, SandboxUnavailable, default_runner


class DefaultRunnerTests(unittest.TestCase):
    def test_captures_exit_code_stdout_stderr(self):
        o = default_runner([sys.executable, "-c", "import sys; print('out'); sys.stderr.write('err'); sys.exit(3)"], 30, 10_000)
        self.assertEqual((o.returncode, o.stdout.strip(), o.stderr, o.timed_out), (3, "out", "err", False))

    def test_output_is_bounded(self):
        o = default_runner([sys.executable, "-c", "import sys; sys.stdout.write('x' * 5_000_000)"], 60, 1000)
        self.assertEqual(len(o.stdout), 1000)
        self.assertGreaterEqual(o.dropped_bytes, 4_999_000)

    def test_timeout_kills_process(self):
        t = time.monotonic()
        o = default_runner([sys.executable, "-c", "import time; time.sleep(60)"], 1, 1000)
        self.assertTrue(o.timed_out)
        self.assertLess(time.monotonic() - t, 15)

    def test_missing_binary_raises_unavailable(self):
        with self.assertRaises(SandboxUnavailable):
            default_runner(["definitely-not-a-real-docker-binary"], 5, 100)
        with self.assertRaises(SandboxUnavailable):
            DockerManager(lambda a, t, m: default_runner(["definitely-not-a-real-docker-binary"], t, m)).check_available()


if __name__ == "__main__":
    unittest.main()
