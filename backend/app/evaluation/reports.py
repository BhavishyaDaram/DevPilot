"""JSON and Markdown report builders for benchmark runs."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1


def build_report(runner, executor, manifest: dict, results: list, aggregate: dict, has_reviewer: bool, pricing=None) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runner": {"name": runner.name, "kind": runner.kind, "description": runner.description, "has_reviewer": has_reviewer},
        "executor": {"name": executor.name, "isolation": executor.isolation},
        "benchmark": {"benchmark_sha256": manifest["benchmark_sha256"], "n_tasks": manifest["n_tasks"]},
        "pricing_usd_per_mtok": None if pricing is None else {"input": pricing.input_per_mtok, "output": pricing.output_per_mtok},
        "success_definition": {
            "tests_passing": "visible regression tests (original copies) AND hidden acceptance tests pass, no sandbox failure, no tamper/security violation",
            "issue_resolved": "tests_passing AND the Reviewer approved; null when the runner has no Reviewer",
        },
        "aggregate": aggregate,
        "tasks": [r.to_dict() for r in results],
        "caveats": caveats(runner, executor, aggregate),
    }


def caveats(runner, executor, agg) -> list:
    notes = []
    if runner.kind == "baseline":
        notes.append(f"BASELINE RUN: '{runner.name}' is not an AI agent. These numbers validate the benchmark and harness; they are NOT DevPilot agent performance.")
    if executor.name == "host-trusted-fixtures":
        notes.append("Executed WITHOUT a container: only hash-verified benchmark fixtures were run on the host. Agent output must use the docker executor.")
    if agg["n_tasks"] < 30:
        notes.append(f"Small sample (n={agg['n_tasks']}): see the 95% Wilson intervals; differences of a few tasks are not significant.")
    for key, label in [
        ("issue_resolution_rate", "issue resolution (no Reviewer in this runner)"),
        ("first_attempt_success_rate", "first-attempt success (runner reports no retry data)"),
        ("reviewer_acceptance_rate", "reviewer acceptance (no Reviewer)"),
        ("avg_input_tokens", "token usage (not reported by this runner)"),
    ]:
        if agg[key] is None:
            notes.append(f"n/a: {label}.")
    if agg["avg_cost_usd"] is None:
        notes.append("n/a: cost (needs both token data and operator-supplied pricing).")
    return notes


def _format_value(value, pct: bool = False, nd: int = 2) -> str:
    if value is None:
        return "n/a"
    if pct:
        return f"{value * 100:.1f}%"
    if isinstance(value, float):
        return f"{value:.{nd}f}"
    return str(value)


def _format_ci(aggregate: dict, key: str) -> str:
    ci = aggregate.get(key)
    return f" (95% CI {ci[0] * 100:.0f}-{ci[1] * 100:.0f}%)" if ci else ""


def to_markdown(rep: dict) -> str:
    agg, runner = rep["aggregate"], rep["runner"]
    lines = [f"# DevPilot benchmark report - `{runner['name']}`", ""]
    if runner["kind"] == "baseline":
        lines += ["> **BASELINE RUN - not agent performance.** Validates the benchmark and harness only.", ""]
    lines += [
        f"- Generated (UTC): {rep['generated_at_utc']}",
        f"- Runner kind: {runner['kind']} - {runner['description']}",
        f"- Executor: `{rep['executor']['name']}` - {rep['executor']['isolation']}",
        f"- Benchmark: {rep['benchmark']['n_tasks']} tasks, sha256 `{rep['benchmark']['benchmark_sha256'][:16]}...`",
        "",
        "## Aggregate metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
    ]
    rows = [
        ("Issue resolution rate (tests + reviewer)", _format_value(agg["issue_resolution_rate"], True) + _format_ci(agg, "issue_resolution_ci95")),
        ("Tests-passing rate (visible + hidden)", _format_value(agg["tests_passing_rate"], True) + _format_ci(agg, "tests_passing_ci95")),
        ("First-attempt success rate", _format_value(agg["first_attempt_success_rate"], True)),
        ("Average retries", _format_value(agg["avg_retries"])),
        ("Reviewer acceptance rate", _format_value(agg["reviewer_acceptance_rate"], True)),
        ("Average agent run time (s, harness-measured)", _format_value(agg["avg_execution_seconds"], nd=3)),
        ("Average input / output tokens", f"{_format_value(agg['avg_input_tokens'])} / {_format_value(agg['avg_output_tokens'])}"),
        ("Average cost (USD)", _format_value(agg["avg_cost_usd"], nd=4)),
        ("Unrelated-file modification rate", _format_value(agg["unrelated_modification_rate"], True)),
        ("Average unrelated files changed", _format_value(agg["avg_unrelated_files"])),
        ("Sandbox failure rate", _format_value(agg["sandbox_failure_rate"], True)),
        ("Tasks with tamper/security violations", str(agg["tasks_with_violations"])),
        ("Agent crashes", str(agg["agent_errors"])),
    ]
    lines += [f"| {k} | {v} |" for k, v in rows]
    for title, key in (("By category", "by_category"), ("By difficulty", "by_difficulty")):
        lines += ["", f"## {title}", "", "| Group | Tasks | Tests passing | Resolved |", "|---|---|---|---|"]
        lines += [f"| {k} | {v['n']} | {v['tests_passing']} | {_format_value(v['resolved'])} |" for k, v in agg[key].items()]
    lines += ["", "## Per task", "", "| Task | Difficulty | Regression | Hidden | Reviewer | Retries | Unrelated files | Violations |", "|---|---|---|---|---|---|---|---|"]
    for t in rep["tasks"]:
        lines.append(
            f"| {t['task_id']} | {t['difficulty']} | {t['regression']['status']} | {t['hidden']['status']} | "
            f"{_format_value(t['reviewer_approved'])} | {_format_value(t['retries_used'])} | {len(t['unrelated_files'])} | {len(t['violations'])} |"
        )
    lines += ["", "## Definitions and caveats", ""]
    lines += [f"- **{k}**: {v}" for k, v in rep["success_definition"].items()]
    lines += [f"- {c}" for c in rep["caveats"]]
    return "\n".join(lines) + "\n"


def write_report(rep: dict, out_dir: str | Path) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = rep["generated_at_utc"].replace(":", "").replace("-", "").replace("+0000", "Z").split("+")[0]
    base = f"{rep['runner']['name']}__{rep['executor']['name']}__{stamp}"
    json_path, md_path = out / f"{base}.json", out / f"{base}.md"
    json_path.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n")
    md_path.write_text(to_markdown(rep))
    return json_path, md_path
