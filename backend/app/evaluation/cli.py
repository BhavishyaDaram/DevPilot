"""python -m app.evaluation.cli {validate|run} [--runner noop|oracle] [--executor host-trusted|docker]

Run from backend/. `--runner agent` needs GEMINI_API_KEY and Docker and refuses the host-trusted executor.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.evaluation.benchmark import load_manifest, load_tasks, trusted_hashes, validate_task, verify_manifest
from app.evaluation.executors import HostTrustedExecutor, SandboxExecutor
from app.evaluation.harness import run_benchmark
from app.evaluation.metrics import Pricing, aggregate
from app.evaluation.reports import build_report, write_report
from app.evaluation.devpilot_runner import DevPilotRunner
from app.evaluation.runners import NoopRunner, OracleRunner

ROOT = Path(__file__).resolve().parents[3] / "benchmarks"


def make_executor(kind: str, manifest: dict):
    return HostTrustedExecutor(trusted_hashes(manifest)) if kind == "host-trusted" else SandboxExecutor()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="devpilot-eval")
    ap.add_argument("command", choices=["validate", "run"])
    ap.add_argument("--runner", choices=["noop", "oracle", "agent"], default="noop")
    ap.add_argument("--executor", choices=["host-trusted", "docker"], default="docker")
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--out", default=None)
    ap.add_argument("--price-in", type=float), ap.add_argument("--price-out", type=float)
    a = ap.parse_args(argv)
    root = Path(a.root)
    tasks, manifest = load_tasks(root), load_manifest(root)
    executor = make_executor(a.executor, manifest)

    problems = verify_manifest(tasks, manifest)
    if a.command == "validate":
        infos = [validate_task(t, executor) for t in tasks]
        problems += [p for i in infos for p in i["problems"]]
        for i in infos:
            print(f"{'OK  ' if not i['problems'] else 'FAIL'} {i['id']}: buggy hidden={i['buggy']['hidden']} -> fixed hidden={i['fixed']['hidden']}")
        print(f"{len(tasks)} tasks, {len(problems)} problems")
        for p in problems:
            print("  -", p)
        return 1 if problems else 0

    if problems:
        print("manifest mismatch:", *problems, sep="\n  - ")
        return 1
    has_reviewer = a.runner == "agent"
    if a.runner == "agent":
        if a.executor != "docker":
            print("refusing: agent output must be evaluated with --executor docker (never on the host)")
            return 2
        from app.core.config import get_settings
        from app.sandbox.docker_manager import DockerManager
        from app.services.llm import get_llm
        from app.tools.test_runner import execute_tests
        manager = DockerManager()
        manager.check_available()
        runner = DevPilotRunner(get_llm(get_settings()), lambda ws, attempt, run_id: execute_tests(manager, ws, f"bench-{run_id}", attempt, framework="unittest"))
    else:
        runner = NoopRunner() if a.runner == "noop" else OracleRunner(tasks)
    pricing = Pricing(a.price_in, a.price_out) if a.price_in is not None and a.price_out is not None else None
    results = run_benchmark(runner, tasks, executor, has_reviewer=has_reviewer)
    rep = build_report(runner, executor, manifest, results, aggregate(results, pricing), has_reviewer, pricing)
    j, m = write_report(rep, a.out or root / "results")
    print(f"wrote {j}\nwrote {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
