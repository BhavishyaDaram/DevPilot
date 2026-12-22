"""LangGraph workflow definition delegating each step to Pipeline."""
from __future__ import annotations

from typing import TypedDict

from app.orchestration.pipeline import STEPS, ApprovalError, Pipeline


class GraphState(TypedDict, total=False):
    run_id: str
    status: str
    approval: dict


def _next_or_end(state: GraphState) -> str:
    return "continue" if state.get("status") == "running" else "stop"


def _review_or_end(state: GraphState) -> str:
    return "approval" if state.get("status") == "awaiting_approval" else "stop"


def build_graph(
    pipeline: Pipeline,
    checkpointer=None,
    *,
    state_graph_cls=None,
    start=None,
    end=None,
    interrupt_fn=None,
    start_step: str | None = None,
):
    if state_graph_cls is None:
        from langgraph.graph import END, START, StateGraph
        from langgraph.types import interrupt

        state_graph_cls = StateGraph
        start = START
        end = END
        interrupt_fn = interrupt

    entry = start_step if start_step in STEPS else STEPS[0]

    def make_step_node(step: str):
        def node(state: GraphState) -> dict:
            return {"status": pipeline.run_step(state["run_id"], step)}

        node.__name__ = step
        return node

    def approval_node(state: GraphState) -> dict:
        decision = interrupt_fn({"run_id": state["run_id"], "waiting_for": "human_approval"})
        return {"approval": decision if isinstance(decision, dict) else {"approved": False}}

    def publish_node(state: GraphState) -> dict:
        approval = state.get("approval") or {}
        actor = approval.get("actor", "unknown")
        try:
            if approval.get("approved") is True:
                return {"status": pipeline.approve(state["run_id"], actor).status}
            return {"status": pipeline.reject(state["run_id"], actor, approval.get("reason", "")).status}
        except ApprovalError as exc:
            return {"status": "publish_refused", "approval": {**approval, "error": str(exc)}}

    graph = state_graph_cls(GraphState)
    for step in STEPS:
        graph.add_node(step, make_step_node(step))
    graph.add_node("approval", approval_node)
    graph.add_node("publish", publish_node)

    graph.add_edge(start, entry)
    for current, nxt in zip(STEPS[:-2], STEPS[1:-1]):
        graph.add_conditional_edges(current, _next_or_end, {"continue": nxt, "stop": end})
    graph.add_conditional_edges("validate", _next_or_end, {"continue": "review", "stop": end})
    graph.add_conditional_edges("review", _review_or_end, {"approval": "approval", "stop": end})
    graph.add_edge("approval", "publish")
    graph.add_edge("publish", end)

    return graph.compile(checkpointer=checkpointer) if checkpointer is not None else graph.compile()
