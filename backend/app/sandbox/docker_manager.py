"""Wrapper around the docker CLI for running and managing sandbox containers."""
from __future__ import annotations

import subprocess
import threading
from dataclasses import dataclass
from typing import Callable


class SandboxUnavailable(RuntimeError):
    """Raised when Docker is unavailable; callers must not fall back to host execution."""


@dataclass
class RunOutput:
    returncode: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    dropped_bytes: int = 0


Runner = Callable[[list, "float | None", int], RunOutput]


def default_runner(argv: list, timeout: float | None, max_bytes: int, cwd: str | None = None, env: dict | None = None) -> RunOutput:
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env=env)
    except FileNotFoundError as exc:
        raise SandboxUnavailable(f"{argv[0]} executable not found") from exc

    bufs = [bytearray(), bytearray()]
    dropped = [0, 0]

    def pump(stream, index):
        while True:
            chunk = stream.read1(65536)
            if not chunk:
                return
            room = max_bytes - len(bufs[index])
            if room > 0:
                bufs[index] += chunk[:room]
            dropped[index] += max(len(chunk) - max(room, 0), 0)

    threads = [threading.Thread(target=pump, args=(s, i), daemon=True) for i, s in enumerate((proc.stdout, proc.stderr))]
    for thread in threads:
        thread.start()

    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        proc.wait()

    for thread in threads:
        thread.join(timeout=5)
    for stream in (proc.stdout, proc.stderr):
        stream.close()

    return RunOutput(
        returncode=proc.returncode,
        stdout=bufs[0].decode("utf-8", errors="replace"),
        stderr=bufs[1].decode("utf-8", errors="replace"),
        timed_out=timed_out,
        dropped_bytes=sum(dropped),
    )


class DockerManager:
    def __init__(self, runner: Runner = default_runner):
        self._run = runner

    def check_available(self) -> None:
        try:
            out = self._run(["docker", "version", "--format", "{{.Server.Version}}"], 15, 10_000)
        except SandboxUnavailable:
            raise
        if out.returncode != 0 or out.timed_out:
            raise SandboxUnavailable("docker daemon is not reachable")

    def image_exists(self, image: str) -> bool:
        return self._run(["docker", "image", "inspect", "--format", "{{.Id}}", image], 15, 10_000).returncode == 0

    def run_container(self, argv: list, timeout: float, max_bytes: int) -> RunOutput:
        return self._run(argv, timeout, max_bytes)

    def oom_killed(self, name: str) -> bool:
        out = self._run(["docker", "inspect", "--format", "{{.State.OOMKilled}}", name], 15, 10_000)
        return out.returncode == 0 and out.stdout.strip() == "true"

    def remove(self, name: str) -> None:
        try:
            self._run(["docker", "rm", "-f", name], 30, 10_000)
        except Exception:
            pass
