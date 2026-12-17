import unittest

from app.sandbox.policies import PolicyError, SandboxPolicy, build_run_argv, size_to_mb


def flag_value(argv, flag):
    return argv[argv.index(flag) + 1]


class PolicyValidationTests(unittest.TestCase):
    def test_defaults_valid(self):
        SandboxPolicy().validate()

    def test_rejections(self):
        bad = [dict(image="ubuntu:latest"), dict(image="evil/img"), dict(cpus=0), dict(cpus=64),
               dict(memory="0m"), dict(memory="512"), dict(memory="999g"), dict(memory="8m"),
               dict(pids_limit=100000), dict(pids_limit=1), dict(timeout_seconds=0), dict(timeout_seconds=99999),
               dict(uid=0), dict(uid=1), dict(tmpfs_size="9999m"), dict(max_output_bytes=10**9)]
        for kw in bad:
            with self.subTest(kw=kw), self.assertRaises(PolicyError):
                SandboxPolicy(**kw).validate()

    def test_size_parse(self):
        self.assertEqual((size_to_mb("512m"), size_to_mb("2g")), (512, 2048))


class BuildArgvTests(unittest.TestCase):
    def setUp(self):
        self.argv = build_run_argv(SandboxPolicy(), "devpilot-r-0-abc", "/tmp/x/workspace", ["python", "-m", "pytest"])

    def test_isolation_flags_present(self):
        a = self.argv
        self.assertEqual(flag_value(a, "--network"), "none")
        self.assertEqual(flag_value(a, "--user"), "10001:10001")
        self.assertEqual(flag_value(a, "--cap-drop"), "ALL")
        self.assertEqual(flag_value(a, "--security-opt"), "no-new-privileges")
        self.assertIn("--read-only", a)
        self.assertIn("--pull=never", a)
        self.assertEqual(flag_value(a, "--cpus"), "1.0")
        self.assertEqual(flag_value(a, "--memory"), "512m")
        self.assertEqual(flag_value(a, "--memory-swap"), "512m")   # swap == memory: no swap
        self.assertEqual(flag_value(a, "--pids-limit"), "128")
        self.assertTrue(flag_value(a, "--tmpfs").startswith("/tmp:rw,nosuid,size=64m"))

    def test_dangerous_options_absent(self):
        for bad in ["--privileged", "--pid", "--ipc", "--cap-add", "--device", "--volumes-from", "--env-file",
                    "--userns", "--net=host", "--network=host", "seccomp=unconfined"]:
            self.assertNotIn(bad, self.argv)  # exact tokens ('--pids-limit' is legitimate)
        self.assertNotIn("host", self.argv)
        self.assertFalse(any("docker.sock" in a for a in self.argv))

    def test_single_mount_and_fixed_env(self):
        self.assertEqual(self.argv.count("-v"), 1)
        self.assertEqual(flag_value(self.argv, "-v"), "/tmp/x/workspace:/workspace:rw")
        envs = [self.argv[i + 1] for i, v in enumerate(self.argv) if v == "-e"]
        self.assertEqual(sorted(envs), ["HOME=/tmp", "PYTHONDONTWRITEBYTECODE=1", "PYTHONUNBUFFERED=1"])

    def test_image_then_command_last(self):
        self.assertEqual(self.argv[-4:], ["devpilot-python-sandbox:3.11", "python", "-m", "pytest"][-4:])

    def test_bad_inputs_rejected(self):
        p = SandboxPolicy()
        for name, path, cmd in [("bad name", "/a", ["x"]), ("n", "relative/path", ["x"]), ("n", "/a:/etc:rw", ["x"]),
                                ("n", "/a,src=/etc", ["x"]), ("n", "/a", []), ("n", "/a", ["x\x00"]), ("n;rm", "/a", ["x"])]:
            with self.subTest(name=name, path=path), self.assertRaises(PolicyError):
                build_run_argv(p, name, path, cmd)


if __name__ == "__main__":
    unittest.main()
