/** Metrics that were not measured are null: show "n/a", never 0. */
export const pct = (v: number | null | undefined): string => (v === null || v === undefined ? "n/a" : `${(v * 100).toFixed(1)}%`);
export const num = (v: number | null | undefined, digits = 2): string => (v === null || v === undefined ? "n/a" : v.toFixed(digits));
export const ci = (v: number[] | null | undefined): string => (v && v.length === 2 ? `${Math.round(v[0] * 100)}-${Math.round(v[1] * 100)}%` : "");

export type Tone = "green" | "red" | "amber" | "blue" | "slate";
const TONES: Record<string, Tone> = {
  completed: "green", passed: "green", ready: "green", approved: "green", fresh: "green",
  failed: "red", tests_failed: "red", review_rejected: "red", environment_failure: "red", sandbox_error: "red", publish_failed: "red",
  error: "red", timeout: "red", oom: "red", rejected_by_user: "slate", cancelled: "slate",
  awaiting_approval: "amber", partial: "amber", stale: "amber", unverified: "amber", no_tests: "amber",
  running: "blue", queued: "blue", indexing: "blue",
};
export const statusTone = (s: string): Tone => TONES[s] ?? "slate";
export const label = (s: string): string => s.replace(/_/g, " ");
export const isActive = (status: string): boolean => status === "queued" || status === "running";
export const needsApproval = (status: string): boolean => status === "awaiting_approval" || status === "publish_failed";
export const isResumable = (status: string): boolean =>
  ["failed", "tests_failed", "environment_failure", "sandbox_error", "review_rejected"].includes(status);
export const isTerminal = (status: string): boolean =>
  ["completed", "failed", "tests_failed", "review_rejected", "environment_failure", "sandbox_error", "rejected_by_user", "cancelled"].includes(status);

export function duration(sec: number | null | undefined): string {
  if (sec === null || sec === undefined) return "n/a";
  if (sec < 60) return `${sec.toFixed(1)}s`;
  const mins = Math.floor(sec / 60);
  const rem = Math.round(sec % 60);
  return `${mins}m ${rem}s`;
}

export function since(iso: string | null | undefined, now: number = Date.now()): string {
  if (!iso) return "";
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

/* ---------- Additions for the redesigned UI (existing helpers above are unchanged) ---------- */
export const isFailed = (status: string): boolean =>
  ["failed", "tests_failed", "review_rejected", "environment_failure", "sandbox_error", "publish_failed"].includes(status);

export type RunBucket = "active" | "approval" | "completed" | "failed" | "other";
/** Group the many backend statuses into the few buckets users filter by. */
export function runBucket(status: string): RunBucket {
  if (isActive(status)) return "active";
  if (needsApproval(status)) return "approval";
  if (status === "completed") return "completed";
  if (isFailed(status)) return "failed";
  return "other";
}

export const dateTime = (iso: string | null | undefined): string =>
  iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "n/a";
export const shortDate = (iso: string | null | undefined): string =>
  iso ? new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" }) : "n/a";
export const clock = (iso: string | null | undefined): string =>
  iso ? new Date(iso).toLocaleTimeString(undefined, { hour12: false }) : "";

export function compact(n: number | null | undefined): string {
  if (n === null || n === undefined) return "n/a";
  return new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(n);
}
