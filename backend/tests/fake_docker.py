"""Simulated Docker daemon: records every argv and lets a test decide what the
'container' does to the mounted scratch directory and what it prints."""
from app.sandbox.docker_manager import RunOutput

PASS = RunOutput(0, "...\n3 passed in 0.02s\n")
FAIL = RunOutput(1, "FAILED tests/test_x.py::test_a - AssertionError\nE   assert 1 == 2\n1 failed, 2 passed in 0.03s\n")


class FakeDocker:
    def __init__(self, on_run=None, available=True, image=True, oom=False):
        self.on_run = on_run or (lambda scratch, argv: PASS)
        self.available, self.image, self.oom = available, image, oom
        self.calls, self.removed, self.scratch_dirs = [], [], []

    def __call__(self, argv, timeout, max_bytes):
        argv = list(argv)
        assert argv[0] == "docker", f"non-docker command attempted: {argv}"
        self.calls.append(argv)
        if argv[1] == "version":
            return RunOutput(0 if self.available else 1, "26.0")
        if argv[1:3] == ["image", "inspect"]:
            return RunOutput(0 if self.image else 1)
        if argv[1] == "run":
            scratch = argv[argv.index("-v") + 1].split(":")[0]
            self.scratch_dirs.append(scratch)
            return self.on_run(scratch, argv)
        if argv[1] == "inspect":
            return RunOutput(0, "true" if self.oom else "false")
        if argv[1] == "rm":
            self.removed.append(argv[-1])
            return RunOutput(0)
        raise AssertionError(f"unexpected docker call {argv}")

    def runs(self):
        return [c for c in self.calls if c[1] == "run"]
