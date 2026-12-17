import { Bug, ClipboardList, Code2, FlaskConical, ShieldCheck, type LucideIcon } from "lucide-react";
import type { AgentName, AgentState } from "../../lib/agents";

export const AGENT_META: Record<AgentName, { icon: LucideIcon; blurb: string }> = {
  Planner: { icon: ClipboardList, blurb: "Plans the change" },
  Coder: { icon: Code2, blurb: "Edits the code" },
  Tester: { icon: FlaskConical, blurb: "Runs tests in Docker" },
  Debugger: { icon: Bug, blurb: "Diagnoses failures" },
  Reviewer: { icon: ShieldCheck, blurb: "Reviews the diff" },
};

export const STATE_META: Record<AgentState, { label: string; text: string; ring: string; dot: string }> = {
  pending: { label: "Pending", text: "text-subtle", ring: "ring-line", dot: "bg-subtle" },
  running: { label: "Running", text: "text-info", ring: "ring-info/50", dot: "bg-info" },
  completed: { label: "Completed", text: "text-ok", ring: "ring-ok/30", dot: "bg-ok" },
  failed: { label: "Failed", text: "text-bad", ring: "ring-bad/40", dot: "bg-bad" },
  retrying: { label: "Retrying", text: "text-warn", ring: "ring-warn/50", dot: "bg-warn" },
};

/** Colour used for an agent's dot/label in event feeds (event agents include non-agent actors like GitHub). */
export function agentColor(agent: string): { dot: string; text: string } {
  const a = agent.toLowerCase();
  if (a.includes("plan")) return { dot: "bg-violet-400", text: "text-violet-400" };
  if (a.includes("cod")) return { dot: "bg-sky-400", text: "text-sky-400" };
  if (a.includes("debug")) return { dot: "bg-amber-400", text: "text-amber-400" };
  if (a.includes("review")) return { dot: "bg-rose-400", text: "text-rose-400" };
  if (a.includes("docker") || a.includes("test") || a.includes("sandbox")) return { dot: "bg-emerald-400", text: "text-emerald-400" };
  if (a.includes("rag")) return { dot: "bg-teal-400", text: "text-teal-400" };
  if (a.includes("human")) return { dot: "bg-accent", text: "text-accent" };
  return { dot: "bg-subtle", text: "text-muted" };
}
