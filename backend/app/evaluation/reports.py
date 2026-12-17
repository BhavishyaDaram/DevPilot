"""JSON + Markdown reports. 'n/a' always means: not measured for this runner."""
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
    c = []
    if runner.kind == "baseline":
        c.append(f"BASELINE RUN: '{runner.name}' is not an AI agent. These numbers validate the benchmark and harness; they are NOT DevPilot agent performance.")
    if executor.name == "host-trusted-fixtures":
        c.append("Executed WITHOUT a container: only hash-verified benchmark fixtures were run on the host. Agent output must use the docker executor.")
    if agg["n_tasks"] < 30:
        c.append(f"Small sample (n={agg['n_tasks']}): see the 95% Wilson intervals; differences of a few tasks are not significant.")
    for key, label in [("issue_resolution_rate", "issue resolution (no Reviewer in this runner)"),
                       ("first_attempt_success_rate", "first-attempt success (runner reports no retry data)"),
                       ("reviewer_acceptance_rate", "reviewer acceptance (no Reviewer)"),
                       ("avg_input_tokens", "token usage (not reported by this runner)")]:
        if agg[key] is None:
            c.append(f"n/a: {label}.")
    if agg["avg_cost_usd"] is None:
        c.append("n/a: cost (needs both token data and operator-supplied pricing).")
    return c


def _f(v, pct=False, nd=2):
    if v is None:
        return "n/a"
    return f"{v * 100:.1f}%" if pct else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def to_markdown(rep: dict) -> str:
    a, r = rep["aggregate"], rep["runner"]
    L = [f"# DevPilot benchmark report - `{r['name']}`", ""]
    if r["kind"] == "baseline":
        L += ["> **BASELINE RUN - not agent performance.** Validates the benchmark and harness only.", ""]
    L += [f"- Generated (UTC): {rep['generated_at_utc']}", f"- Runner kind: {r['kind']} - {r['description']}",
          f"- Executor: `{rep['executor']['name']}` - {rep['executor']['isolation']}",
          f"- Benchmark: {rep['benchmark']['n_tasks']} tasks, sha256 `{rep['benchmark']['benchmark_sha256'][:16]}...`", "",
          "## Aggregate metrics", "", "| Metric | Value |", "|---|---|"]
    ci = lambda k: f" (95% CI {a[k][0]*100:.0f}-{a[k][1]*100:.0f}%)" if a.get(k) else ""
    rows = [
        ("Issue resolution rate (tests + reviewer)", _f(a["issue_resolution_rate"], True) + ci("issue_resolution_ci95")),
        ("Tests-passing rate (visible + hidden)", _f(a["tests_passing_rate"], True) + ci("tests_passing_ci95")),
        ("First-attempt success rate", _f(a["first_attempt_success_rate"], True)),
        ("Average retries", _f(a["avg_retries"])),
        ("Reviewer acceptance rate", _f(a["reviewer_acceptance_rate"], True)),
        ("Average agent run time (s, harness-measured)", _f(a["avg_execution_seconds"], nd=3)),
        ("Average input / output tokens", f"{_f(a['avg_input_tokens'])} / {_f(a['avg_output_tokens'])}"),
        ("Average cost (USD)", _f(a["avg_cost_usd"], nd=4)),
        ("Unrelated-file modification rate", _f(a["unrelated_modification_rate"], True)),
        ("Average unrelated files changed", _f(a["avg_unrelated_files"])),
        ("Sandbox failure rate", _f(a["sandbox_failure_rate"], True)),
        ("Tasks with tamper/security violations", str(a["tasks_with_violations"])),
        ("Agent crashes", str(a["agent_errors"])),
    ]
    L += [f"| {k} | {v} |" for k, v in rows]
    for title, key in (("By category", "by_category"), ("By difficulty", "by_difficulty")):
        L += ["", f"## {title}", "", "| Group | Tasks | Tests passing | Resolved |", "|---|---|---|---|"]
        L += [f"| {k} | {v['n']} | {v['tests_passing']} | {_f(v['resolved'])} |" for k, v in a[key].items()]
    L += ["", "## Per task", "", "| Task | Difficulty | Regression | Hidden | Reviewer | Retries | Unrelated files | Violations |", "|---|---|---|---|---|---|---|---|"]
    for t in rep["tasks"]:
        L.append(f"| {t['task_id']} | {t['difficulty']} | {t['regression']['status']} | {t['hidden']['status']} | "
                 f"{_f(t['reviewer_approved'])} | {_f(t['retries_used'])} | {len(t['unrelated_files'])} | {len(t['violations'])} |")
    L += ["", "## Definitions and caveats", ""]
    L += [f"- **{k}**: {v}" for k, v in rep["success_definition"].items()]
    L += [f"- {c}" for c in rep["caveats"]]
    return "\n".join(L) + "\n"


def write_report(rep: dict, out_dir: str | Path) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = rep["generated_at_utc"].replace(":", "").replace("-", "").replace("+0000", "Z").split("+")[0]
    base = f"{rep['runner']['name']}__{rep['executor']['name']}__{stamp}"
    j, m = out / f"{base}.json", out / f"{base}.md"
    j.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n")
    m.write_text(to_markdown(rep))
    return j, m
