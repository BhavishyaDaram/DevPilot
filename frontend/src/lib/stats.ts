import type { RunSummary } from "../types";
import { runBucket } from "./format";

export interface DayBucket { key: string; label: string; completed: number; failed: number; inProgress: number; total: number }

const dayKey = (d: Date): string => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** Runs per local day for the last `days` days, split into completed / failed / in progress. */
export function dailyActivity(runs: RunSummary[], days = 14, now: Date = new Date()): DayBucket[] {
  const buckets: DayBucket[] = [];
  const index = new Map<string, DayBucket>();
  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
    const b: DayBucket = { key: dayKey(d), label: d.toLocaleDateString(undefined, { month: "short", day: "numeric" }), completed: 0, failed: 0, inProgress: 0, total: 0 };
    buckets.push(b);
    index.set(b.key, b);
  }
  for (const r of runs) {
    const b = index.get(dayKey(new Date(r.created_at)));
    if (!b) continue;
    const bucket = runBucket(r.status);
    if (bucket === "completed") b.completed++;
    else if (bucket === "failed") b.failed++;
    else b.inProgress++;
    b.total++;
  }
  return buckets;
}

export function statusCounts(runs: RunSummary[]): Record<"active" | "approval" | "completed" | "failed" | "other", number> {
  const out = { active: 0, approval: 0, completed: 0, failed: 0, other: 0 };
  for (const r of runs) out[runBucket(r.status)]++;
  return out;
}

/** Completed / (completed + failed). Null when nothing has finished, so the UI can show "n/a". */
export function successRate(runs: RunSummary[]): number | null {
  const c = runs.filter((r) => runBucket(r.status) === "completed").length;
  const f = runs.filter((r) => runBucket(r.status) === "failed").length;
  return c + f === 0 ? null : c / (c + f);
}

export function tokenTotals(runs: RunSummary[]): { input: number; output: number; reporting: number; total: number } {
  let input = 0, output = 0, reporting = 0;
  for (const r of runs) if (r.tokens?.complete) { input += r.tokens.input; output += r.tokens.output; reporting++; }
  return { input, output, reporting, total: runs.length };
}

export function averageDuration(runs: RunSummary[]): number | null {
  const d = runs.map((r) => r.duration_seconds).filter((x): x is number => typeof x === "number");
  return d.length === 0 ? null : d.reduce((a, b) => a + b, 0) / d.length;
}
