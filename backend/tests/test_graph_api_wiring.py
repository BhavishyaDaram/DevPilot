import ast
import logging
import unittest
from pathlib import Path

from app.core.logging import RedactFilter
from app.orchestration.langgraph_graph import build_graph
from app.orchestration.pipeline import STEPS
from app.services.app_service import AppService
from tests.test_agents_pipeline import BAD, GOOD, OK, PLAN, Base, ScriptedLLM

START, END = "__start__", "__end__"
ROOT = Path(__file__).resolve().parents[1] / "app"


class FakeStateGraph:
    """Minimal stand-in for langgraph.StateGraph (nodes, edges, conditional edges, compile/invoke)."""
    def __init__(self, state_cls):
        self.nodes, self.edges, self.cond = {}, {}, {}

    def add_node(self, name, fn):
        self.nodes[name] = fn

    def add_edge(self, a, b):
        self.edges[a] = b

    def add_conditional_edges(self, a, router, mapping):
        self.cond[a] = (router, mapping)

    def compile(self, checkpointer=None):
        g = self

        class Runner:
            def invoke(self, state):
                cur, visited = g.edges[START], []
                while cur != END:
                    state = {**state, **g.nodes[cur](state)}
                    visited.append(cur)
                    cur = g.cond[cur][1][g.cond[cur][0](state)] if cur in g.cond else g.edges[cur]
                return state, visited
        return Runner()


class GraphWiringTests(Base):
    def graph(self, llm, decision):
        p = self.build(llm)
        self.run_id = p.create_run(self.rid, 7, "alice")
        return p, build_graph(p, state_graph_cls=FakeStateGraph, start=START, end=END, interrupt_fn=lambda payload: decision(p, payload))

    def test_approved_path_visits_every_node_in_order_and_publishes(self):
        p, g = self.graph(ScriptedLLM(planner=[PLAN], coder=[GOOD], reviewer=[OK]), lambda p, payload: {"approved": True, "actor": "alice"})
        state, visited = g.invoke({"run_id": self.run_id})
        self.assertEqual(visited, [*STEPS, "approval", "publish"])
        self.assertEqual((state["status"], len(self.gh.created)), ("completed", 1))

    def test_interrupt_payload_identifies_the_run(self):
        seen = []
        p, g = self.graph(ScriptedLLM(planner=[PLAN], coder=[GOOD], reviewer=[OK]), lambda p, payload: seen.append(payload) or {"approved": False})
        g.invoke({"run_id": self.run_id})
        self.assertEqual(seen, [{"run_id": self.run_id, "waiting_for": "human_approval"}])

    def test_rejection_and_missing_decision_never_publish(self):
        for decision in ({"approved": False, "actor": "alice", "reason": "no"}, {}, {"approved": "yes"}, None):
            self.setUp()
            p, g = self.graph(ScriptedLLM(planner=[PLAN], coder=[GOOD], reviewer=[OK]), lambda p, payload, d=decision: d)
            state, visited = g.invoke({"run_id": self.run_id})
            self.assertEqual((state["status"], self.gh.created), ("rejected_by_user", []), decision)

    def test_failures_stop_the_graph_before_approval(self):
        edits = [{"summary": "x", "edits": [{"op": "create", "path": f"tests/e{i}.py", "content": "x=1\n"}]} for i in range(4)]
        diag = {"root_cause": "r", "instructions": "i", "files_to_inspect": []}
        p, g = self.graph(ScriptedLLM(planner=[PLAN], coder=edits, debugger=[diag] * 3), lambda p, payload: self.fail("must not ask for approval"))
        state, visited = g.invoke({"run_id": self.run_id})
        self.assertEqual((state["status"], visited[-1]), ("tests_failed", "validate"))
        self.assertNotIn("approval", visited)

    def test_review_rejection_never_reaches_approval(self):
        extra = {"summary": "x", "edits": [{"op": "create", "path": "tests/m.py", "content": "pass\n"}]}
        p, g = self.graph(ScriptedLLM(planner=[PLAN], coder=[GOOD, extra], reviewer=[BAD, BAD]), lambda p, payload: self.fail("no approval step"))
        state, visited = g.invoke({"run_id": self.run_id})
        self.assertEqual((state["status"], visited[-1]), ("review_rejected", "review"))

    def test_publish_node_reverifies_so_post_review_tampering_is_refused(self):
        def tamper(p, payload):
            ws = Path(p.load(payload["run_id"]).workspace)
            (ws / "app/validators.py").write_text("def validate_email(email):\n    return True\n")
            return {"approved": True, "actor": "alice"}
        p, g = self.graph(ScriptedLLM(planner=[PLAN], coder=[GOOD], reviewer=[OK]), tamper)
        state, _ = g.invoke({"run_id": self.run_id})
        self.assertEqual(state["status"], "publish_refused")
        self.assertIn("changed after review", state["approval"]["error"])
        self.assertEqual(self.gh.created, [])

    def test_graph_structure(self):
        captured = {}

        class Capture(FakeStateGraph):
            def __init__(self, c):
                super().__init__(c)
                captured["g"] = self
        p = self.build(ScriptedLLM())
        build_graph(p, state_graph_cls=Capture, start=START, end=END, interrupt_fn=lambda x: {})
        g = captured["g"]
        self.assertEqual(set(g.nodes), {*STEPS, "approval", "publish"})
        self.assertEqual(g.edges, {START: STEPS[0], "approval": "publish", "publish": END})   # publish only reachable via approval
        self.assertEqual(g.cond["review"][1], {"approval": "approval", "stop": END})
        for a, b in zip(STEPS[:-1], STEPS[1:]):
            self.assertEqual(g.cond[a][1]["continue"], b)


class RealLangGraphAndResumeTests(Base):
    def test_real_langgraph_executes_to_interrupt_and_resumes_to_publish(self):
        from langgraph.checkpoint.memory import MemorySaver
        from langgraph.types import Command

        p = self.build(ScriptedLLM(planner=[PLAN], coder=[GOOD], reviewer=[OK]), workflow_engine="langgraph")
        run_id = p.create_run(self.rid, 7, "alice")
        status = p.execute(run_id)
        self.assertEqual(status, "awaiting_approval")
        st = p.load(run_id)
        self.assertEqual(st.workflow_engine, "langgraph")
        self.assertEqual([s["step"] for s in st.stages], list(STEPS))
        self.assertTrue(all(s["duration_seconds"] is not None for s in st.stages))
        self.assertTrue(all(s["started_at"] and s["finished_at"] for s in st.stages))

        # Also test direct graph resume with MemorySaver + Command(resume=...)
        p2 = self.build(ScriptedLLM(planner=[PLAN], coder=[GOOD], reviewer=[OK]), workflow_engine="langgraph")
        run_id2 = p2.create_run(self.rid, 7, "alice")
        g = build_graph(p2, checkpointer=MemorySaver())
        cfg = {"configurable": {"thread_id": run_id2}}
        out1 = g.invoke({"run_id": run_id2}, config=cfg)
        self.assertIn("__interrupt__", out1)
        out2 = g.invoke(Command(resume={"approved": True, "actor": "alice"}), config=cfg)
        self.assertEqual(out2["status"], "completed")
        self.assertEqual(len(self.gh.created), 1)

    def test_resume_failed_run_continues_from_safe_step(self):
        # First fail in planner with invalid JSON
        p = self.build(ScriptedLLM(planner=["bad", "still bad", PLAN], coder=[GOOD], reviewer=[OK]), workflow_engine="langgraph")
        run_id = p.create_run(self.rid, 7, "alice")
        self.assertEqual(p.execute(run_id), "failed")
        st = p.load(run_id)
        self.assertEqual(st.phase, "plan")
        self.assertEqual([s["step"] for s in st.stages], ["acquire", "analyze", "plan"])
        self.assertEqual(st.stages[-1]["status"], "failed")

        # Resume should continue from 'plan' without repeating 'acquire' or 'analyze'
        resumed_status = p.resume(run_id)
        self.assertEqual(resumed_status, "awaiting_approval")
        st2 = p.load(run_id)
        self.assertEqual([s["step"] for s in st2.stages], ["acquire", "analyze", "plan", "plan", "branch", "code", "validate", "review"])
        self.assertEqual(st2.stages[3]["attempt"], 2)


class ApiWiringTests(unittest.TestCase):
    """FastAPI is not installed in the build environment, so the HTTP layer is checked statically."""
    def setUp(self):
        self.tree = ast.parse((ROOT / "api/routes.py").read_text())

    def routes(self):
        out = []
        for n in ast.walk(self.tree):
            if isinstance(n, ast.FunctionDef):
                for d in n.decorator_list:
                    if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and isinstance(d.func.value, ast.Name) and d.func.value.id == "router":
                        out.append((n, d.func.attr, d.args[0].value if d.args else ""))
        return out

    def test_every_route_requires_authentication_except_register_and_login(self):
        public = {"register", "login"}
        for fn, method, path in self.routes():
            deps = ast.dump(fn.args)
            if fn.name in public:
                self.assertNotIn("current_user", deps)
            else:
                self.assertTrue("current_user" in deps or "stream_user" in deps, f"{method.upper()} {path} is not authenticated")
        self.assertEqual({fn.name for fn, *_ in self.routes()} & public, public)

    def test_only_the_stream_endpoint_accepts_a_query_token(self):
        users = [fn.name for fn, *_ in self.routes() if "stream_user" in ast.dump(fn.args)]
        self.assertEqual(users, ["run_stream"])

    def test_routes_only_call_service_methods_that_exist(self):
        calls = {n.func.attr for n in ast.walk(self.tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and isinstance(n.func.value, ast.Name) and n.func.value.id == "svc"}
        self.assertTrue(calls)
        missing = {c for c in calls if not hasattr(AppService, c)}
        self.assertEqual(missing, set())

    def test_route_table_is_complete_and_unambiguous(self):
        table = {(m, p) for _, m, p in self.routes()}
        for needed in [("post", "/runs/{run_id}/approve"), ("post", "/runs/{run_id}/reject"), ("post", "/runs/{run_id}/resume"),
                       ("get", "/runs/{run_id}/stream"), ("get", "/repositories/{repo_id}/issues"),
                       ("post", "/repositories/{repo_id}/index"), ("get", "/repositories/{repo_id}/search"),
                       ("get", "/evaluation/reports"), ("get", "/settings"), ("get", "/pull-requests"), ("post", "/runs")]:
            self.assertIn(needed, table)
        self.assertEqual(len(table), len(self.routes()))
        names = [fn.name for fn, *_ in self.routes()]
        self.assertEqual(len(names), len(set(names)))

    def test_no_route_exposes_secrets_or_raw_state_paths(self):
        src = (ROOT / "api/routes.py").read_text()
        for bad in ["github_token", "jwt_secret", "gemini_api_key", "get_secret_value"]:
            self.assertNotIn(bad, src)

    def test_main_registers_routers_and_handlers(self):
        src = (ROOT / "main.py").read_text()
        for needle in ["include_router(health.router)", "include_router(routes.router)", "exception_handler(ServiceError)",
                       "exception_handler(Exception)", "CORSMiddleware", "recover_orphans"]:
            self.assertIn(needle, src)
        ast.parse(src)


class LoggingTests(unittest.TestCase):
    def test_redaction_filter(self):
        rec = logging.LogRecord("x", logging.INFO, "f", 1, "token %s and Bearer abc.def.ghi", ("ghp_" + "a" * 36,), None)
        RedactFilter().filter(rec)
        out = rec.getMessage()
        self.assertNotIn("ghp_", out)
        self.assertNotIn("abc.def.ghi", out)


if __name__ == "__main__":
    unittest.main()
