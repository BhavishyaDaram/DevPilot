"""LangGraph wiring of the DevPilot workflow (Supervisor graph).

Every node delegates to the SAME `Pipeline.run_step` logic used by the native engine, so behaviour is identical.
The graph adds: conditional routing, a checkpointer, and a LangGraph `interrupt` for HUMAN APPROVAL. Publishing happens
only in the `publish` node after an explicit approval value is supplied on resume.

STATUS: the wiring logic is unit-tested with a minimal stand-in for StateGraph (tests/test_langgraph_wiring.py). It has
NOT been executed against the real `langgraph` package in the offline build environment; the native engine
(WORKFLOW_ENGINE=native) is the verified default."""
from __future__ import annotations

from typing import TypedDict

from app.orchestration.pipeline import STEPS, ApprovalError, Pipeline


class GraphState(TypedDict, total=False):
    run_id: str
    status: str
    approval: dict


def build_graph(pipeline: Pipeline, checkpointer=None, *, state_graph_cls=None, start=None, end=None, interrupt_fn=None, start_step: str | None = None):
    if state_graph_cls is None:
        from langgraph.graph import END, START, StateGraph
        from langgraph.types import interrupt
        state_graph_cls, start, end, interrupt_fn = StateGraph, START, END, interrupt

    entry = start_step if start_step in STEPS else STEPS[0]

    def step_node(step: str):
        def node(state: GraphState) -> dict:
            return {"status": pipeline.run_step(state["run_id"], step)}
        node.__name__ = step
        return node

    def approval_node(state: GraphState) -> dict:
        decision = interrupt_fn({"run_id": state["run_id"], "waiting_for": "human_approval"})   # pauses until resumed
        return {"approval": decision if isinstance(decision, dict) else {"approved": False}}

    def publish_node(state: GraphState) -> dict:
        a = state.get("approval") or {}
        try:
            if a.get("approved") is True:
                return {"status": pipeline.approve(state["run_id"], a.get("actor", "unknown")).status}   # re-verifies tests/review/hash
            return {"status": pipeline.reject(state["run_id"], a.get("actor", "unknown"), a.get("reason", "")).status}
        except ApprovalError as exc:
            return {"status": "publish_refused", "approval": {**a, "error": str(exc)}}

    g = state_graph_cls(GraphState)
    for step in STEPS:
        g.add_node(step, step_node(step))
    g.add_node("approval", approval_node)
    g.add_node("publish", publish_node)
    g.add_edge(start, entry)
    cont = lambda s: "continue" if s.get("status") == "running" else "stop"   # noqa: E731
    for a, b in zip(STEPS[:-2], STEPS[1:-1]):
        g.add_conditional_edges(a, cont, {"continue": b, "stop": end})
    g.add_conditional_edges("validate", cont, {"continue": "review", "stop": end})
    g.add_conditional_edges("review", lambda s: "approval" if s.get("status") == "awaiting_approval" else "stop", {"approval": "approval", "stop": end})
    g.add_edge("approval", "publish")
    g.add_edge("publish", end)
    return g.compile(checkpointer=checkpointer) if checkpointer is not None else g.compile()
