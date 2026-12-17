import type { RunState } from "../types";
import { isActive } from "./format";

/** The five specialised agents shown in the live workspace. */
export const AGENTS = ["Planner", "Coder", "Tester", "Debugger", "Reviewer"] as const;
export type AgentName = (typeof AGENTS)[number];
export type AgentState = "pending" | "running" | "completed" | "failed" | "retrying";

export interface AgentStatus {
  name: AgentName;
  state: AgentState;
  /** How many recorded executions this agent has had in this run. */
  attempts: number;
  durationSeconds: number | null;
  /** The agent's own latest output (or input) summary, straight from the backend. */
  summary: string;
  /** Short caption when there is nothing to report (never invented activity). */
  note: string;
}

/** Map a backend agent label (e.g. "Docker sandbox") to one of the five agents. */
export function normalizeAgent(raw: string): AgentName | null {
  const a = raw.toLowerCase();
  if (a.includes("plan")) return "Planner";
  if (a.includes("cod")) return "Coder";
  if (a.includes("debug")) return "Debugger";
  if (a.includes("review")) return "Reviewer";
  if (a.includes("test") || a.includes("docker") || a.includes("sandbox")) return "Tester";
  return null;
}

const PHASE_AGENT: Record<string, AgentName> = { plan: "Planner", code: "Coder", validate: "Tester", review: "Reviewer" };

/**
 * Derive each agent's state strictly from what the backend reported: recorded stages first,
 * then structured run state (plan, test runs, diagnoses, review). Nothing is simulated.
 */
export function deriveAgents(s: RunState, status: string, phase: string): AgentStatus[] {
  const stages = s.stages ?? [];
  const active = isActive(status);
  const finishedOk = status === "completed" || status === "awaiting_approval";

  return AGENTS.map((name): AgentStatus => {
    const mine = stages.filter((st) => normalizeAgent(st.agent) === name);
    const base = { name, attempts: mine.length, durationSeconds: null as number | null, summary: "", note: "" };

    if (mine.length > 0) {
      const latest = mine[mine.length - 1];
      const total = mine.reduce((sum, st) => sum + (st.duration_seconds ?? 0), 0);
      let state: AgentState;
      if (latest.status === "running") state = mine.length > 1 || latest.attempt > 1 ? "retrying" : "running";
      else if (latest.status === "completed") state = "completed";
      else state = "failed";
      return { ...base, state, durationSeconds: total > 0 ? total : null, summary: latest.error || latest.output_summary || latest.input_summary };
    }

    // No stage record: fall back to structured state the backend already exposes.
    if (name === "Planner" && s.plan.issue_summary) return { ...base, state: "completed", attempts: 1, summary: s.plan.issue_summary };
    if (name === "Coder" && (s.diff.files?.length ?? 0) > 0) return { ...base, state: "completed", attempts: 1, summary: `${s.diff.files?.length} file(s) changed` };
    if (name === "Tester" && s.test_runs.length > 0) {
      const last = s.test_runs[s.test_runs.length - 1];
      return { ...base, state: last.status === "passed" ? "completed" : "failed", attempts: s.test_runs.length, durationSeconds: s.test_runs.reduce((a, t) => a + t.duration_seconds, 0), summary: `exit ${last.exit_code ?? "n/a"}` };
    }
    if (name === "Debugger" && s.diagnoses.length > 0) return { ...base, state: "completed", attempts: s.diagnoses.length, summary: s.diagnoses[s.diagnoses.length - 1].root_cause };
    if (name === "Reviewer" && s.review.approved !== undefined) return { ...base, state: s.review.approved ? "completed" : "failed", attempts: s.review_rounds + 1, summary: s.review.review_summary ?? "" };

    if (active && PHASE_AGENT[phase] === name) return { ...base, state: "running" };
    return { ...base, state: "pending", note: name === "Debugger" && finishedOk ? "Not needed" : "Waiting" };
  });
}
