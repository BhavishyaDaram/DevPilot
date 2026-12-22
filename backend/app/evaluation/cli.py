"""CLI entrypoint for benchmark validation and evaluation runs."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.evaluation.benchmark import load_manifest, load_tasks, trusted_hashes, validate_task, verify_manifest
from app.evaluation.devpilot_runner import DevPilotRunner
from app.evaluation.executors import HostTrustedExecutor, SandboxExecutor
from app.evaluation.harness import run_benchmark
from app.evaluation.metrics import Pricing, aggregate
from app.evaluation.reports import build_report, write_report
from app.evaluation.runners import NoopRunner, OracleRunner

ROOT = Path(__file__).resolve().parents[3] / "benchmarks"


def make_executor(kind: str, manifest: dict):
    return HostTrustedExecutor(trusted_hashes(manifest)) if kind == "host-trusted" else SandboxExecutor()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="devpilot-eval")
    parser.add_argument("command", choices=["validate", "run"])
    parser.add_argument("--runner", choices=["noop", "oracle", "agent"], default="noop")
    parser.add_argument("--executor", choices=["host-trusted", "docker"], default="docker")
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--out", default=None)
    parser.add_argument("--price-in", type=float)
    parser.add_argument("--price-out", type=float)
    args = parser.parse_args(argv)

    root = Path(args.root)
    tasks, manifest = load_tasks(root), load_manifest(root)
    executor = make_executor(args.executor, manifest)

    problems = verify_manifest(tasks, manifest)
    if args.command == "validate":
        infos = [validate_task(task, executor) for task in tasks]
        problems += [p for info in infos for p in info["problems"]]
        for info in infos:
            status = "OK  " if not info["problems"] else "FAIL"
            print(f"{status} {info['id']}: buggy hidden={info['buggy']['hidden']} -> fixed hidden={info['fixed']['hidden']}")
        print(f"{len(tasks)} tasks, {len(problems)} problems")
        for problem in problems:
            print("  -", problem)
        return 1 if problems else 0

    if problems:
        print("manifest mismatch:", *problems, sep="\n  - ")
        return 1

    has_reviewer = args.runner == "agent"
    if args.runner == "agent":
        if args.executor != "docker":
            print("refusing: agent output must be evaluated with --executor docker (never on the host)")
            return 2
        from app.core.config import get_settings
        from app.sandbox.docker_manager import DockerManager
        from app.services.llm import get_llm
        from app.tools.test_runner import execute_tests

        manager = DockerManager()
        manager.check_available()
        runner = DevPilotRunner(
            get_llm(get_settings()),
            lambda ws, attempt, run_id: execute_tests(manager, ws, f"bench-{run_id}", attempt, framework="unittest"),
        )
    else:
        runner = NoopRunner() if args.runner == "noop" else OracleRunner(tasks)

    pricing = Pricing(args.price_in, args.price_out) if args.price_in is not None and args.price_out is not None else None
    results = run_benchmark(runner, tasks, executor, has_reviewer=has_reviewer)
    report = build_report(runner, executor, manifest, results, aggregate(results, pricing), has_reviewer, pricing)
    json_path, md_path = write_report(report, args.out or root / "results")
    print(f"wrote {json_path}\nwrote {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
