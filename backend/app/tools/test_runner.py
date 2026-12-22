"""Test command builder and sandboxed test execution helpers."""
from __future__ import annotations

from pathlib import Path

from app.sandbox.docker_manager import DockerManager
from app.sandbox.execution import SandboxResult, execute_in_sandbox
from app.sandbox.policies import SandboxPolicy
from app.tools.base import ToolError, resolve_in_workspace
from app.tools.repository import _walk, detect_project_type

SUPPORTED = ("pytest", "unittest")


def _unittest_discover_args(root: str | Path) -> list[str]:
    """Use root discovery normally; scope -s/-t when tests live under a single non-package directory."""
    root_r = Path(root).resolve()
    py_tests = [
        p.relative_to(root_r).as_posix()
        for p in _walk(root_r)
        if p.suffix == ".py" and (p.name.startswith("test_") or p.name.endswith("_test.py"))
    ]
    if not py_tests:
        return ["python", "-m", "unittest", "discover", "-v"]
    has_root_tests = any("/" not in t or t.startswith(("tests/", "test/")) for t in py_tests)
    if has_root_tests or (root_r / "__init__.py").exists():
        return ["python", "-m", "unittest", "discover", "-v"]
    top_dirs = {t.split("/", 1)[0] for t in py_tests if "/" in t}
    if len(top_dirs) == 1:
        sub = next(iter(top_dirs))
        if not sub.startswith("-") and (root_r / sub).is_dir() and not (root_r / sub / "__init__.py").exists():
            return ["python", "-m", "unittest", "discover", "-s", sub, "-t", sub, "-v"]
    return ["python", "-m", "unittest", "discover", "-v"]


def detect_test_framework(root: str | Path) -> str:
    fw = detect_project_type(root)["test_framework"]
    if fw not in SUPPORTED:
        raise ToolError("unsupported_framework", f"test framework {fw!r} is not supported (Python only for now)")
    return fw


def build_test_command(framework: str, root: str | Path, paths: list | None = None) -> list:
    safe = []
    for p in paths or []:
        if not isinstance(p, str) or p.startswith("-"):
            raise ToolError("invalid_path", "test paths must not look like options")
        target = resolve_in_workspace(root, p)
        if not target.exists():
            raise ToolError("not_found", f"{p} does not exist")
        safe.append(target.relative_to(Path(root).resolve()).as_posix())
    if framework == "pytest":
        return ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", "-rfE", *safe]
    if framework == "unittest":
        if not safe:
            return _unittest_discover_args(root)
        return ["python", "-m", "unittest", "-v", *[s.removesuffix(".py").replace("/", ".") for s in safe]]
    raise ToolError("unsupported_framework", f"unsupported framework {framework!r}")


def execute_tests(
    manager: DockerManager,
    root: str | Path,
    run_id: str,
    attempt: int = 0,
    *,
    policy: SandboxPolicy | None = None,
    paths: list | None = None,
    framework: str | None = None,
) -> SandboxResult:
    fw = framework or detect_test_framework(root)
    return execute_in_sandbox(
        manager,
        root,
        build_test_command(fw, root, paths),
        fw,
        run_id=run_id,
        attempt=attempt,
        policy=policy,
    )


def collect_test_results(result: SandboxResult) -> dict:
    return {
        "status": result.status,
        "exit_code": result.exit_code,
        "tests": result.tests,
        "duration_seconds": result.duration_seconds,
        "timed_out": result.timed_out,
        "oom_killed": result.oom_killed,
        "reason": result.reason,
    }


def get_test_logs(result: SandboxResult, max_chars: int = 20_000) -> str:
    text = result.output
    return text if len(text) <= max_chars else "[...truncated...]\n" + text[-max_chars:]
