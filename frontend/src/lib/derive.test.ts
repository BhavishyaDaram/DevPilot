import { describe, expect, it } from "vitest";
import { AGENTS, deriveAgents, normalizeAgent } from "./agents";
import { runBucket } from "./format";
import { highlightLine, langFromPath, normalizeLang } from "./highlight";
import { averageDuration, dailyActivity, statusCounts, successRate, tokenTotals } from "./stats";
import type { RunState, RunSummary, StageRecord } from "../types";

const stage = (p: Partial<StageRecord>): StageRecord => ({
  seq: 0, step: "plan", agent: "Planner", status: "completed", attempt: 1, started_at: "", finished_at: "", duration_seconds: 1,
  input_summary: "", output_summary: "", tool_calls: [], tokens: { input: 0, output: 0, calls: 0, complete: true }, error: "", ...p,
});
const state = (p: Partial<RunState> = {}): RunState => ({
  run_id: "r", owner: "o", repo: "r", issue_number: 1, requested_by: "u", status: "running", phase: "plan", error: "", default_branch: "main",
  head_commit: "", branch: "", issue: {}, project: {}, index: {}, context: [], plan: {}, test_runs: [], diagnoses: [], retries_used: 0,
  diff: {}, review: {}, review_rounds: 0, commit_sha: "", pr: {}, tokens: { input: 0, output: 0, complete: false }, ...p,
});
const byName = (list: ReturnType<typeof deriveAgents>) => Object.fromEntries(list.map((a) => [a.name, a]));

describe("agents", () => {
  it("normalises backend agent labels", () => {
    expect(normalizeAgent("Docker sandbox")).toBe("Tester");
    expect(normalizeAgent("Planner")).toBe("Planner");
    expect(normalizeAgent("Debugger")).toBe("Debugger");
    expect(normalizeAgent("GitHub")).toBeNull();
  });
  it("never fabricates activity: everything pending when nothing was reported", () => {
    const a = deriveAgents(state(), "completed", "approval");
    expect(a.map((x) => x.name)).toEqual([...AGENTS]);
    expect(a.every((x) => x.state === "pending")).toBe(true);
    expect(byName(a).Debugger.note).toBe("Not needed");
  });
  it("derives state from recorded stages, including retries and failures", () => {
    const s = state({ stages: [
      stage({ seq: 1, step: "code", agent: "Coder", status: "completed" }),
      stage({ seq: 2, step: "code", agent: "Coder", status: "running", attempt: 2 }),
      stage({ seq: 3, step: "review", agent: "Reviewer", status: "failed", error: "boom" }),
    ] });
    const a = byName(deriveAgents(s, "running", "code"));
    expect(a.Coder.state).toBe("retrying");
    expect(a.Coder.attempts).toBe(2);
    expect(a.Reviewer.state).toBe("failed");
    expect(a.Reviewer.summary).toBe("boom");
  });
  it("falls back to structured state and the active phase", () => {
    const s = state({ plan: { issue_summary: "fix" }, test_runs: [{ seq: 0, attempt: 0, status: "failed", exit_code: 1, tests: {}, duration_seconds: 2, timed_out: false, oom_killed: false, reason: null, container: "", output_tail: "" }], diagnoses: [{ category: "x", root_cause: "why", instructions: "", files: [], used_llm: false, repeated: false }] });
    const a = byName(deriveAgents(s, "running", "code"));
    expect(a.Planner.state).toBe("completed");
    expect(a.Tester.state).toBe("failed");
    expect(a.Debugger.state).toBe("completed");
    expect(a.Coder.state).toBe("running");
    expect(a.Reviewer.state).toBe("pending");
  });
});

const run = (p: Partial<RunSummary>): RunSummary => ({ id: "x", status: "completed", phase: "approval", issue_number: 1, created_at: "2026-03-10T12:00:00", owner: "o", repo: "r", title: "t", requested_by: "u", retries_used: 0, ...p });

describe("stats", () => {
  const now = new Date(2026, 2, 10, 18, 0, 0);
  const runs = [run({ id: "a" }), run({ id: "b", status: "tests_failed" }), run({ id: "c", status: "running", created_at: "2026-03-09T09:00:00" }), run({ id: "d", status: "awaiting_approval", created_at: "2020-01-01T00:00:00" })];
  it("buckets statuses", () => {
    expect(runBucket("running")).toBe("active");
    expect(runBucket("awaiting_approval")).toBe("approval");
    expect(runBucket("publish_failed")).toBe("approval");
    expect(runBucket("review_rejected")).toBe("failed");
    expect(runBucket("rejected_by_user")).toBe("other");
    expect(statusCounts(runs)).toEqual({ active: 1, approval: 1, completed: 1, failed: 1, other: 0 });
  });
  it("builds a fixed-length daily series and ignores runs outside the window", () => {
    const d = dailyActivity(runs, 14, now);
    expect(d).toHaveLength(14);
    expect(d[13]).toMatchObject({ completed: 1, failed: 1, inProgress: 0, total: 2 });
    expect(d[12]).toMatchObject({ inProgress: 1, total: 1 });
    expect(d.reduce((s, b) => s + b.total, 0)).toBe(3);
  });
  it("reports n/a (null) instead of zero when nothing was measured", () => {
    expect(successRate([])).toBeNull();
    expect(successRate(runs)).toBe(0.5);
    expect(averageDuration(runs)).toBeNull();
    expect(averageDuration([run({ duration_seconds: 10 }), run({ duration_seconds: 20 })])).toBe(15);
    expect(tokenTotals(runs).reporting).toBe(0);
    expect(tokenTotals([run({ tokens: { input: 5, output: 7, complete: true } }), run({ tokens: { input: 99, output: 99, complete: false } })])).toEqual({ input: 5, output: 7, reporting: 1, total: 2 });
  });
});

describe("highlight", () => {
  it("detects languages", () => {
    expect(langFromPath("app/x.py")).toBe("python");
    expect(langFromPath("src/a.tsx")).toBe("js");
    expect(langFromPath("README.md")).toBe("text");
    expect(normalizeLang("typescript")).toBe("js");
    expect(normalizeLang("markdown")).toBe("text");
  });
  it("tokenises python and keeps the text lossless", () => {
    const line = 'def check(email):  # validate';
    const t = highlightLine(line, "python");
    expect(t.map((x) => x.t).join("")).toBe(line);
    expect(t.find((x) => x.t === "def")?.c).toBe("tok-kw");
    expect(t.find((x) => x.t === "check")?.c).toBe("tok-fn");
    expect(t.find((x) => x.t.startsWith("#"))?.c).toBe("tok-com");
  });
  it("does not treat a # inside a string as a comment", () => {
    const t = highlightLine('x = "a # b"', "python");
    expect(t.some((x) => x.c === "tok-com")).toBe(false);
    expect(t.find((x) => x.c === "tok-str")?.t).toBe('"a # b"');
  });
  it("leaves plain text untouched", () => {
    expect(highlightLine("hello (world)", "text")).toEqual([{ t: "hello (world)" }]);
  });
});
