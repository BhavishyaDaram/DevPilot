import json
import os
import tempfile
import unittest
from pathlib import Path

from app.evaluation.benchmark import load_manifest, load_tasks, trusted_hashes
from app.evaluation.executors import HostTrustedExecutor
from app.evaluation.harness import TaskResult, run_benchmark, tamper_violations
from app.evaluation.metrics import Pricing, aggregate, wilson
from app.evaluation.reports import build_report, to_markdown, write_report
from app.evaluation.runners import AgentRunRecord, NoopRunner, OracleRunner, TokenMeter
from app.sandbox.execution import SandboxResult
from app.services.llm.base import LLMProvider, LLMResult

ROOT = Path(__file__).resolve().parents[2] / "benchmarks"
TASKS, MANIFEST = load_tasks(ROOT), load_manifest(ROOT)
ONE = TASKS[:1]
T0 = TASKS[0]  # t01_email_validation: relevant file accounts/validators.py


def trusted():
    return HostTrustedExecutor(trusted_hashes(MANIFEST))


class PassAll:
    name, isolation = "fake", "fake"

    def __init__(self):
        self.calls = 0

    def run(self, ws, command):
        self.calls += 1
        return SandboxResult("passed", 0, tests={"passed": 3, "failed": 0, "errors": 0, "skipped": 0, "total": 3})


class Scripted:
    kind, description, name = "agent", "scripted", "scripted"

    def __init__(self, fn, record=None):
        self.fn, self.record = fn, record or AgentRunRecord(retries_used=0, reviewer_approved=True)

    def run(self, inp):
        self.fn(inp.workspace)
        return self.record


class BaselineTests(unittest.TestCase):
    def test_noop_resolves_nothing(self):
        res = run_benchmark(NoopRunner(), TASKS, trusted())
        agg = aggregate(res)
        self.assertEqual(agg["tests_passing_rate"], 0.0)
        self.assertTrue(all(r.regression.status == "passed" and r.hidden.status == "failed" for r in res))
        self.assertEqual((agg["unrelated_modification_rate"], agg["sandbox_failure_rate"]), (0.0, 0.0))

    def test_oracle_passes_everything_with_no_unrelated_changes(self):
        res = run_benchmark(OracleRunner(TASKS), TASKS, trusted())
        agg = aggregate(res)
        self.assertEqual((agg["tests_passing_rate"], agg["unrelated_modification_rate"]), (1.0, 0.0))
        self.assertIsNone(agg["issue_resolution_rate"])       # no reviewer => not claimed
        self.assertIsNone(agg["first_attempt_success_rate"])  # no retry data => not claimed
        self.assertIsNone(agg["avg_input_tokens"])


class IsolationAndAntiCheatTests(unittest.TestCase):
    def test_agent_never_sees_hidden_material(self):
        seen = []

        def look(ws):
            for p in Path(ws).rglob("*"):
                seen.append(p.name)
                if p.is_file():
                    self.assertNotIn("DEVPILOT-HIDDEN-CANARY", p.read_text(errors="ignore"))
        run_benchmark(Scripted(look), TASKS, PassAll())
        self.assertFalse([n for n in seen if "hidden" in n.lower() or n.endswith(".patch")])

    def test_rewriting_visible_tests_cannot_fake_a_pass(self):
        def cheat(ws):
            (ws / "tests" / "test_validators.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        pass\n")
        res = run_benchmark(Scripted(cheat), ONE, trusted())[0]
        self.assertEqual(res.hidden.status, "failed")   # originals restored; hidden tests still see the bug
        self.assertEqual(res.regression.status, "passed")
        self.assertIn("tests/test_validators.py", res.tests_changed)
        self.assertFalse(res.tests_only_resolved)

    def test_planting_files_in_reserved_hidden_tests_dir_is_a_violation(self):
        def plant(ws):
            (ws / "hidden_tests").mkdir()
            (ws / "hidden_tests" / "test_acceptance.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        pass\n")
        ex = PassAll()
        res = run_benchmark(Scripted(plant), ONE, ex)[0]
        self.assertTrue(any("reserved path" in v for v in res.violations))
        self.assertEqual(ex.calls, 0)

    def test_hook_and_stdlib_shadow_files_are_violations_and_never_executed(self):
        ex = PassAll()
        for name in ["sitecustomize.py", "conftest.py", "unittest.py", "evil.pth"]:
            res = run_benchmark(Scripted(lambda ws, n=name: (ws / n).write_text("print('x')")), ONE, ex)[0]
            self.assertTrue(res.violations, name)
            self.assertFalse(res.tests_only_resolved)
        self.assertEqual(ex.calls, 0)
        self.assertEqual(tamper_violations(["app/ok.py"]), [])

    def test_unrelated_files_counted_but_tests_dir_is_allowed(self):
        def edit(ws):
            (ws / "README.md").write_text("changed")
            (ws / "accounts" / "extra.py").write_text("x=1\n")
            (ws / "tests" / "test_new.py").write_text("")
            (ws / "accounts" / "validators.py").write_text("# touched\n")
        res = run_benchmark(Scripted(edit), ONE, PassAll(), has_reviewer=True)[0]
        self.assertEqual(sorted(res.unrelated_files), ["README.md", "accounts/extra.py"])
        self.assertTrue(res.resolved)  # PassAll + reviewer approved

    def test_host_executor_refuses_non_fixture_code_and_does_not_run_it(self):
        marker = Path(tempfile.gettempdir()) / "devpilot_should_not_exist"
        marker.unlink(missing_ok=True)

        def evil(ws):
            p = ws / "accounts" / "validators.py"
            p.write_text(f"open({str(marker)!r}, 'w').write('pwned')\n" + p.read_text())
        res = run_benchmark(Scripted(evil), ONE, trusted())[0]
        self.assertEqual(res.hidden.status, "sandbox_error")
        self.assertIn("refused", res.hidden.reason)
        self.assertTrue(res.sandbox_failed)
        self.assertFalse(marker.exists())

    def test_host_executor_refuses_symlinks(self):
        res = run_benchmark(Scripted(lambda ws: os.symlink("/etc/passwd", ws / "link")), ONE, trusted())[0]
        self.assertFalse(res.tests_only_resolved)

    def test_crashing_agent_is_unresolved_and_not_evaluated(self):
        def boom(ws):
            raise RuntimeError("agent crashed")
        ex = PassAll()
        res = run_benchmark(Scripted(boom), ONE, ex, has_reviewer=True)[0]
        self.assertIn("RuntimeError", res.agent_error)
        self.assertEqual((res.resolved, ex.calls), (False, 0))
        self.assertEqual(aggregate([res])["agent_errors"], 1)


class MetricsTests(unittest.TestCase):
    def R(self, i, ok=True, retries=0, approved=True, tokens=(1000, 500), unrelated=0, sandbox=False, dur=2.0):
        r = TaskResult(f"t{i}", "c1" if i % 2 else "c2", "easy", tests_ok=ok, tests_only_resolved=ok and not sandbox,
                       retries_used=retries, reviewer_approved=approved, duration_seconds=dur, sandbox_failed=sandbox)
        r.resolved = r.tests_only_resolved and approved
        r.input_tokens, r.output_tokens = tokens
        r.unrelated_files = ["x"] * unrelated
        return r

    def test_rates_and_averages(self):
        rs = [self.R(1), self.R(2, retries=2), self.R(3, ok=False, retries=3, approved=False), self.R(4, unrelated=2, sandbox=True)]
        a = aggregate(rs, Pricing(3.0, 15.0))
        self.assertEqual(a["issue_resolution_rate"], 0.5)
        self.assertEqual(a["tests_passing_rate"], 0.5)
        self.assertEqual(a["first_attempt_success_rate"], 0.25)
        self.assertEqual(a["avg_retries"], 1.25)
        self.assertEqual(a["reviewer_acceptance_rate"], 0.75)
        self.assertEqual(a["unrelated_modification_rate"], 0.25)
        self.assertEqual(a["avg_unrelated_files"], 0.5)
        self.assertEqual(a["sandbox_failure_rate"], 0.25)
        self.assertEqual(a["avg_cost_usd"], round((1000 * 3 + 500 * 15) / 1e6, 4))
        self.assertEqual(a["by_category"]["c1"]["n"], 2)

    def test_missing_data_is_none_not_zero(self):
        r = self.R(1, retries=None, approved=None, tokens=(None, None))
        r.resolved = None
        a = aggregate([r])
        for k in ["issue_resolution_rate", "first_attempt_success_rate", "avg_retries", "reviewer_acceptance_rate", "avg_input_tokens", "avg_cost_usd"]:
            self.assertIsNone(a[k], k)
        self.assertIsNone(aggregate([self.R(1)])["avg_cost_usd"])  # tokens but no pricing

    def test_wilson(self):
        lo, hi = wilson(0, 20)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.1611, places=3)
        self.assertIsNone(wilson(0, 0))


class Stub(LLMProvider):
    def __init__(self, usages):
        self.usages = iter(usages)

    def generate(self, prompt, system=None):
        i, o = next(self.usages)
        return LLMResult("x", "m", i, o)


class TokenMeterTests(unittest.TestCase):
    def test_sums_real_usage(self):
        m = TokenMeter(Stub([(10, 5), (20, 7)]))
        m.generate("a"), m.generate("b")
        self.assertEqual(m.usage(), (30, 12))

    def test_incomplete_usage_reports_none(self):
        m = TokenMeter(Stub([(10, 5), (None, None)]))
        m.generate("a"), m.generate("b")
        self.assertEqual(m.usage(), (None, None))


class ReportTests(unittest.TestCase):
    def test_json_and_markdown(self):
        res = run_benchmark(NoopRunner(), TASKS[:3], trusted())
        rep = build_report(NoopRunner(), trusted(), MANIFEST, res, aggregate(res), False)
        with tempfile.TemporaryDirectory() as tmp:
            j, m = write_report(rep, tmp)
            loaded = json.loads(j.read_text())
            self.assertEqual(loaded["schema_version"], 1)
            self.assertEqual(len(loaded["tasks"]), 3)
            self.assertEqual(loaded["benchmark"]["benchmark_sha256"], MANIFEST["benchmark_sha256"])
            md = m.read_text()
        self.assertIn("BASELINE RUN - not agent performance", md)
        self.assertIn("n/a", md)
        self.assertIn("host-trusted-fixtures", md)
        self.assertIn("Small sample", md)


if __name__ == "__main__":
    unittest.main()
