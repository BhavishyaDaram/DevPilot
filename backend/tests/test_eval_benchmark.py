import filecmp
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from app.evaluation.benchmark import (CANARY, HIDDEN_COMMAND, REGRESSION_COMMAND, build_eval_workspace, leak_problems,
                                      load_manifest, load_tasks, patch_paths, prepare_workspace, trusted_hashes,
                                      validate_task, verify_manifest)
from app.evaluation.executors import HostTrustedExecutor

ROOT = Path(__file__).resolve().parents[2] / "benchmarks"
CATEGORIES = {"input_validation", "off_by_one", "sorting", "exception_handling", "api_status_codes",
              "data_transformation", "boundary_conditions", "null_checks", "filtering", "business_logic"}


class StructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = load_tasks(ROOT)
        cls.manifest = load_manifest(ROOT)

    def test_twenty_tasks_two_per_category(self):
        self.assertEqual(len(self.tasks), 20)
        self.assertEqual(len({t.id for t in self.tasks}), 20)
        self.assertEqual(Counter(t.category for t in self.tasks), Counter({c: 2 for c in CATEGORIES}))
        self.assertEqual({t.difficulty for t in self.tasks}, {"easy", "medium", "hard"})

    def test_every_task_has_required_pieces(self):
        for t in self.tasks:
            with self.subTest(t=t.id):
                self.assertTrue(t.issue_body and t.acceptance_criteria and t.relevant_files)
                self.assertTrue((t.repo_dir / "tests").is_dir())
                self.assertTrue(list(t.hidden_dir.glob("test_*.py")))
                self.assertTrue(t.patch_path.is_file())
                self.assertEqual(patch_paths(t), t.relevant_files)

    def test_no_private_material_in_agent_visible_places(self):
        for t in self.tasks:
            self.assertEqual(leak_problems(t), [], t.id)

    def test_agent_workspace_contains_only_the_sample_repo(self):
        t = self.tasks[0]
        with tempfile.TemporaryDirectory() as tmp:
            ws = prepare_workspace(t, Path(tmp) / "ws")
            names = [p.relative_to(ws).as_posix() for p in ws.rglob("*")]
            self.assertFalse([n for n in names if "hidden" in n or n.endswith(".patch")])
            blob = "".join(p.read_text(errors="ignore") for p in ws.rglob("*") if p.is_file())
            self.assertNotIn(CANARY, blob)

    def test_hidden_tests_fail_on_buggy_in_visible_tests_pass(self):
        # visible tests must NOT reveal the bug: they pass on buggy code
        for t in self.tasks[:3]:
            with tempfile.TemporaryDirectory() as tmp:
                ws = prepare_workspace(t, Path(tmp) / "w")
                r = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                                   cwd=ws, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_manifest_matches_files(self):
        self.assertEqual(verify_manifest(self.tasks, self.manifest), [])

    def test_manifest_detects_tampering(self):
        bad = json.loads(json.dumps(self.manifest))
        bad["tasks"][self.tasks[0].id]["hidden_sha256"] = "0" * 64
        self.assertTrue(verify_manifest(self.tasks, bad))

    def test_regeneration_is_reproducible(self):
        sys.path.insert(0, str(ROOT / "authoring"))
        try:
            import build
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as tmp:
            m = build.build(Path(tmp))
            self.assertEqual(m, self.manifest)
            cmp = filecmp.dircmp(tmp, ROOT, ignore=["authoring", "results", "__pycache__"])
            self.assertEqual(cmp.diff_files + cmp.left_only + cmp.right_only, [])


class RealValidationTests(unittest.TestCase):
    """Actually runs every task's tests (fixtures only; hash-verified, host-trusted)."""

    def test_all_tasks_validate(self):
        tasks, manifest = load_tasks(ROOT), load_manifest(ROOT)
        ex = HostTrustedExecutor(trusted_hashes(manifest))
        problems = [p for t in tasks for p in validate_task(t, ex)["problems"]]
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
