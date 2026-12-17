"""Sandbox policy: every isolation setting lives here and is validated before use.

The docker argv is built ONLY from validated policy fields plus a fixed
command list; nothing from an LLM, an issue, or repository content is ever
interpolated into it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

DEFAULT_IMAGE = "devpilot-python-sandbox:3.11"
ALLOWED_IMAGES = frozenset({DEFAULT_IMAGE})
SIZE_RE = re.compile(r"^([1-9][0-9]{0,4})([mg])$")
CONTAINER_WORKDIR = "/workspace"


class PolicyError(ValueError):
    pass


def size_to_mb(value: str) -> int:
    m = SIZE_RE.match(value or "")
    if not m:
        raise PolicyError(f"invalid size {value!r} (use e.g. 512m or 2g)")
    return int(m.group(1)) * (1024 if m.group(2) == "g" else 1)


@dataclass(frozen=True)
class SandboxPolicy:
    image: str = DEFAULT_IMAGE
    cpus: float = 1.0
    memory: str = "512m"
    pids_limit: int = 128
    timeout_seconds: int = 120
    tmpfs_size: str = "64m"
    max_output_bytes: int = 1_000_000
    max_file_size_mb: int = 50
    uid: int = 10001

    def validate(self, allowed_images: frozenset[str] = ALLOWED_IMAGES) -> "SandboxPolicy":
        if self.image not in allowed_images:
            raise PolicyError(f"image {self.image!r} is not in the allowlist")
        if not 0 < self.cpus <= 4:
            raise PolicyError("cpus must be in (0, 4]")
        if not 16 <= size_to_mb(self.memory) <= 4096:
            raise PolicyError("memory must be between 16m and 4096m")
        if not 1 <= size_to_mb(self.tmpfs_size) <= 512:
            raise PolicyError("tmpfs_size must be between 1m and 512m")
        if not 8 <= self.pids_limit <= 512:
            raise PolicyError("pids_limit must be in [8, 512]")
        if not 1 <= self.timeout_seconds <= 600:
            raise PolicyError("timeout_seconds must be in [1, 600]")
        if not 1000 <= self.uid <= 65000:
            raise PolicyError("uid must be a non-root id in [1000, 65000]")
        if not 1 <= self.max_file_size_mb <= 500 or not 1000 <= self.max_output_bytes <= 10_000_000:
            raise PolicyError("file-size or output limits out of range")
        return self


def build_run_argv(policy: SandboxPolicy, name: str, scratch_dir: str, command: list[str]) -> list[str]:
    """`docker run` argv for one isolated test execution (no shell involved)."""
    policy.validate()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", name):
        raise PolicyError("invalid container name")
    if any(c in scratch_dir for c in ":,\n\r\x00") or not scratch_dir.startswith("/"):
        raise PolicyError("scratch path must be absolute and free of ':' ',' and control characters")
    if not command or not all(isinstance(c, str) and "\x00" not in c for c in command):
        raise PolicyError("command must be a non-empty list of strings")
    fsize = policy.max_file_size_mb * 1024 * 1024
    return [
        "docker", "run", "--name", name,
        "--pull=never",                       # only the prebuilt local image; never fetch
        "--network", "none",                  # no network of any kind
        "--user", f"{policy.uid}:{policy.uid}",
        "--cpus", str(policy.cpus),
        "--memory", policy.memory, "--memory-swap", policy.memory,
        "--pids-limit", str(policy.pids_limit),
        "--read-only",                        # immutable root filesystem
        "--tmpfs", f"/tmp:rw,nosuid,size={policy.tmpfs_size}",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--ulimit", f"fsize={fsize}:{fsize}",
        "--ulimit", "nofile=1024:1024",
        "--label", "devpilot=sandbox",
        "-v", f"{scratch_dir}:{CONTAINER_WORKDIR}:rw",   # a private COPY of the workspace
        "-w", CONTAINER_WORKDIR,
        "-e", "HOME=/tmp", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "PYTHONUNBUFFERED=1",
        policy.image, *command,
    ]
