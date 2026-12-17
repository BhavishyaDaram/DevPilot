import type { RunEvent, StageRecord } from "../types";

/** Ordered pipeline phases shown by the execution monitor. */
export const PHASES = ["acquire", "analyze", "plan", "branch", "code", "validate", "review", "approval"] as const;
export const PHASE_LABELS: Record<string, string> = {
  acquire: "Fetch issue & clone", analyze: "Inspect & index (RAG)", plan: "Planner", branch: "Create branch",
  code: "Coder", validate: "Docker tests / debug loop", review: "Independent review", approval: "Human approval",
};

export function phaseState(phase: string, status: string, index: number): "done" | "active" | "todo" | "failed" {
  const current = PHASES.indexOf(phase as (typeof PHASES)[number]);
  const failed = ["failed", "tests_failed", "review_rejected", "environment_failure", "sandbox_error"].includes(status);
  if (status === "completed" || status === "rejected_by_user") return "done";
  if (index < current) return "done";
  if (index === current) return failed ? "failed" : "active";
  return "todo";
}

export function stageProgressState(phase: string, status: string, index: number, stages?: StageRecord[]): "done" | "active" | "todo" | "failed" {
  if (!stages || stages.length === 0) return phaseState(phase, status, index);
  const step = PHASES[index];
  if (step === "approval") {
    if (status === "completed" || status === "rejected_by_user") return "done";
    if (status === "awaiting_approval") return "active";
    if (status === "publish_failed") return "failed";
    return "todo";
  }
  const matches = stages.filter((s) => s.step === step);
  const latest = matches[matches.length - 1];
  if (!latest) return phaseState(phase, status, index);
  if (latest.status === "completed") return "done";
  if (latest.status === "running") return "active";
  return "failed";
}

const str = (v: unknown): string => (typeof v === "string" ? v : v === undefined || v === null ? "" : String(v));

/** One human-readable line per execution event (the activity timeline). */
export function describeEvent(e: RunEvent): { agent: string; text: string } {
  const d = e.data;
  switch (e.type) {
    case "run_created": return { agent: "Supervisor", text: `Run created for ${str(d.repository)} issue #${str(d.issue)}` };
    case "run_started": return { agent: "Supervisor", text: `Workflow started (${str(d.engine) || "native"})` };
    case "run_resumed": return { agent: "Supervisor", text: `Resumed workflow from ${str(d.from_step)} (${str(d.engine) || "native"})` };
    case "stage_started": return { agent: str(d.agent) || "Supervisor", text: `Started stage: ${PHASE_LABELS[str(d.step)] ?? str(d.step)} (attempt ${str(d.attempt) || "1"})` };
    case "stage_finished": return { agent: str(d.agent) || "Supervisor", text: `${PHASE_LABELS[str(d.step)] ?? str(d.step)} ${str(d.status)}${d.duration_seconds !== undefined && d.duration_seconds !== null ? ` in ${str(d.duration_seconds)}s` : ""}${d.output_summary ? ` — ${str(d.output_summary)}` : ""}` };
    case "issue_fetched": return { agent: "GitHub", text: `Fetched issue: ${str(d.title)}` };
    case "repository_cloned": return { agent: "GitHub", text: `Cloned ${str(d.branch)} at ${str(d.commit).slice(0, 8)}` };
    case "repository_inspected": return { agent: "Repository tools", text: `Detected ${str(d.primary_language)} project, test framework: ${str(d.test_framework) || "none"}` };
    case "indexing_finished": return { agent: "RAG indexer", text: `Index ${str(d.status)}: +${str(d.added)} new, ${str(d.modified)} modified, ${str(d.deleted)} deleted, ${str(d.unchanged)} unchanged` };
    case "retrieval": return { agent: "RAG", text: `Retrieved ${Array.isArray(d.chunks) ? d.chunks.length : 0} code chunks` };
    case "plan_created": return { agent: "Planner", text: `Plan: ${str(d.summary)}` };
    case "branch_created": return { agent: "Git", text: `Created branch ${str(d.branch)}` };
    case "code_applied": return { agent: "Coder", text: `Edited ${Array.isArray(d.files) ? d.files.join(", ") : ""}` };
    case "tests_finished": return { agent: "Docker sandbox", text: `Tests ${str(d.status)} (exit ${str(d.exit_code)}, attempt ${str(d.attempt)})` };
    case "loop_diagnosis": return { agent: "Debugger", text: `Diagnosed failure (${str(d.category)})${d.repeated ? " - repeated" : ""}` };
    case "loop_no_progress": return { agent: "Supervisor", text: "Coder changed nothing; stopping instead of rerunning identical code" };
    case "loop_coder_error": return { agent: "Coder", text: `Coder failed: ${str(d.error)}` };
    case "review_finished": return { agent: "Reviewer", text: `Review round ${str(d.round)}: ${d.approved ? "approved" : "rejected"}` };
    case "rework_applied": return { agent: "Coder", text: `Rework after review: ${Array.isArray(d.files) ? d.files.join(", ") : ""}` };
    case "awaiting_approval": return { agent: "Supervisor", text: "Waiting for human approval" };
    case "approved_by_user": return { agent: "Human", text: `Approved by ${str(d.actor)}` };
    case "rejected_by_user": return { agent: "Human", text: `Rejected by ${str(d.actor)}${d.reason ? `: ${str(d.reason)}` : ""}` };
    case "committed": return { agent: "Git", text: `Committed ${str(d.sha).slice(0, 8)}` };
    case "branch_pushed": return { agent: "Git", text: `Pushed ${str(d.branch)}` };
    case "pull_request_created": return { agent: "GitHub", text: `Pull request #${str(d.number)} ${d.created ? "opened" : "already existed"}` };
    case "publish_failed": return { agent: "GitHub", text: `Publish failed: ${str(d.error)}` };
    case "run_stopped": return { agent: "Supervisor", text: `Stopped: ${str(d.status)} - ${str(d.reason)}` };
    case "run_failed": return { agent: "Supervisor", text: `Failed in ${str(d.step)}: ${str(d.error)}` };
    default: return { agent: "Supervisor", text: e.type.replace(/_/g, " ") };
  }
}

/** Parse a Server-Sent-Events text buffer; returns complete events plus the unconsumed remainder. */
export function parseSse(buffer: string): { events: RunEvent[]; ended: boolean; rest: string } {
  const events: RunEvent[] = [];
  let ended = false;
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    if (block.startsWith("event: end")) { ended = true; continue; }
    const line = block.split("\n").find((l) => l.startsWith("data: "));
    if (!line) continue;
    try { events.push(JSON.parse(line.slice(6)) as RunEvent); } catch { /* ignore a malformed frame */ }
  }
  return { events, ended, rest };
}
