"""Regenerate benchmarks/{sample_repos,bug_cases,hidden_tests,manifest.json} from tasks_data.py.

    python3 benchmarks/authoring/build.py [OUT_DIR]     (default: benchmarks/)
"""
import difflib
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "backend"))
from tasks_data import TASKS, V  # noqa: E402

CANARY = "DEVPILOT-HIDDEN-CANARY"


def buggy_source(t):
    src = t["fixed"]
    for fixed_snippet, buggy_snippet in t["bugs"]:
        assert src.count(fixed_snippet) == 1, (t["id"], fixed_snippet)
        src = src.replace(fixed_snippet, buggy_snippet)
    assert src != t["fixed"], t["id"]
    return src


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def build(out: Path) -> dict:
    from app.evaluation.benchmark import compute_task_hashes, load_tasks
    for t in TASKS:
        rel = f"{t['pkg']}/{t['module']}.py"
        buggy, fixed = buggy_source(t), t["fixed"]
        repo = out / "sample_repos" / t["id"]
        write(repo / t["pkg"] / "__init__.py", "")
        write(repo / rel, buggy)
        write(repo / "tests" / "__init__.py", "")
        write(repo / "tests" / f"test_{t['module']}.py", t["visible"])
        write(repo / "README.md", f"# {t['pkg']}\n\nSmall Python library. Run the tests with `{V}`.\n")
        write(out / "bug_cases" / f"{t['id']}.json", json.dumps({
            "id": t["id"], "title": t["issue_title"], "category": t["category"], "difficulty": t["difficulty"],
            "issue_title": t["issue_title"], "issue_body": t["issue_body"],
            "acceptance_criteria": t["criteria"], "relevant_files": [rel],
            "expected_behavior": t["issue_body"], "test_command": V,
        }, indent=2) + "\n")
        hidden = out / "hidden_tests" / t["id"]
        write(hidden / "test_acceptance.py", f"# {CANARY}-{t['id']}\n" + t["hidden"])
        patch = "".join(difflib.unified_diff(buggy.splitlines(True), fixed.splitlines(True), f"a/{rel}", f"b/{rel}"))
        write(hidden / "reference.patch", patch)
    tasks = load_tasks(out)
    per_task = {t.id: compute_task_hashes(t) for t in tasks}
    manifest = {"manifest_version": 1, "n_tasks": len(tasks), "tasks": per_task}
    manifest["benchmark_sha256"] = hashlib.sha256(json.dumps(per_task, sort_keys=True).encode()).hexdigest()
    write(out / "manifest.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent
    m = build(target)
    print(f"built {m['n_tasks']} tasks into {target}; benchmark_sha256={m['benchmark_sha256']}")
