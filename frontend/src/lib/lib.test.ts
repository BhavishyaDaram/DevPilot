import { describe, expect, it } from "vitest";
import { parseUnifiedDiff } from "./diff";
import { PHASES, describeEvent, parseSse, phaseState, stageProgressState } from "./events";
import { ci, duration, isActive, isResumable, isTerminal, needsApproval, num, pct, since, statusTone } from "./format";
import type { RunEvent } from "../types";

const DIFF = `diff --git a/app/validators.py b/app/validators.py
index 111..222 100644
--- a/app/validators.py
+++ b/app/validators.py
@@ -1,3 +1,3 @@
 def validate_email(email):
-    return "@" in email
+    return bool(email) and "@" in email
 # end
diff --git a/tests/test_new.py b/tests/test_new.py
new file mode 100644
--- /dev/null
+++ b/tests/test_new.py
@@ -0,0 +1,2 @@
+def test_x():
+    pass
`;

describe("format", () => {
  it("shows n/a for unmeasured metrics, never 0", () => {
    expect(pct(null)).toBe("n/a");
    expect(pct(undefined)).toBe("n/a");
    expect(num(null)).toBe("n/a");
    expect(pct(0)).toBe("0.0%");
    expect(pct(0.8389)).toBe("83.9%");
    expect(num(1.2346, 3)).toBe("1.235");
    expect(ci([0.8389, 1])).toBe("84-100%");
    expect(ci(null)).toBe("");
  });
  it("classifies run states", () => {
    expect(statusTone("completed")).toBe("green");
    expect(statusTone("tests_failed")).toBe("red");
    expect(statusTone("awaiting_approval")).toBe("amber");
    expect(statusTone("something_new")).toBe("slate");
    expect(isActive("running")).toBe(true);
    expect(isActive("awaiting_approval")).toBe(false);
    expect(needsApproval("awaiting_approval")).toBe(true);
    expect(needsApproval("completed")).toBe(false);
    expect(isTerminal("completed")).toBe(true);
    expect(isTerminal("running")).toBe(false);
    expect(isResumable("failed")).toBe(true);
    expect(isResumable("tests_failed")).toBe(true);
    expect(isResumable("completed")).toBe(false);
    expect(duration(null)).toBe("n/a");
    expect(duration(12.34)).toBe("12.3s");
    expect(duration(125)).toBe("2m 5s");
  });
  it("formats relative time", () => {
    const now = Date.parse("2026-01-01T00:10:00Z");
    expect(since("2026-01-01T00:09:30Z", now)).toBe("30s ago");
    expect(since("2026-01-01T00:05:00Z", now)).toBe("5m ago");
    expect(since("2025-12-31T21:10:00Z", now)).toBe("3h ago");
    expect(since(null)).toBe("");
  });
});

describe("parseUnifiedDiff", () => {
  const files = parseUnifiedDiff(DIFF);
  it("splits files and statuses", () => {
    expect(files.map((f) => [f.path, f.status, f.additions, f.deletions])).toEqual([
      ["app/validators.py", "modified", 1, 1], ["tests/test_new.py", "added", 2, 0]]);
  });
  it("tracks line numbers per hunk", () => {
    const lines = files[0].hunks[0].lines;
    expect(lines.map((l) => l.kind)).toEqual(["ctx", "del", "add", "ctx"]);
    expect(lines[1]).toMatchObject({ oldNo: 2, newNo: null });
    expect(lines[2]).toMatchObject({ oldNo: null, newNo: 2 });
    expect(lines[3]).toMatchObject({ oldNo: 3, newNo: 3 });
    expect(files[1].hunks[0].lines[0]).toMatchObject({ newNo: 1, kind: "add" });
  });
  it("handles empty input", () => {
    expect(parseUnifiedDiff("")).toEqual([]);
  });
});

const ev = (id: number, type: string, data: Record<string, unknown> = {}): RunEvent => ({ id, type, data, created_at: "2026-01-01T00:00:00Z" });

describe("events", () => {
  it("describes events with the responsible agent", () => {
    expect(describeEvent(ev(1, "plan_created", { summary: "fix it" }))).toEqual({ agent: "Planner", text: "Plan: fix it" });
    expect(describeEvent(ev(2, "tests_finished", { status: "failed", exit_code: 1, attempt: 0 })).agent).toBe("Docker sandbox");
    expect(describeEvent(ev(3, "rejected_by_user", { actor: "al", reason: "no" })).text).toBe("Rejected by al: no");
    expect(describeEvent(ev(4, "some_new_event")).text).toBe("some new event");
  });
  it("computes phase progress", () => {
    const idx = (p: string) => PHASES.indexOf(p as (typeof PHASES)[number]);
    expect(phaseState("validate", "running", idx("plan"))).toBe("done");
    expect(phaseState("validate", "running", idx("validate"))).toBe("active");
    expect(phaseState("validate", "running", idx("review"))).toBe("todo");
    expect(phaseState("validate", "tests_failed", idx("validate"))).toBe("failed");
    expect(phaseState("approval", "completed", idx("approval"))).toBe("done");
    expect(stageProgressState("plan", "failed", idx("plan"), [
      { seq: 0, step: "acquire", agent: "GitHub", status: "completed", attempt: 1, started_at: "", finished_at: "", duration_seconds: 1, input_summary: "", output_summary: "", tool_calls: [], tokens: { input: 0, output: 0, calls: 0, complete: true }, error: "" },
      { seq: 1, step: "plan", agent: "Planner", status: "failed", attempt: 1, started_at: "", finished_at: "", duration_seconds: 1, input_summary: "", output_summary: "", tool_calls: [], tokens: { input: 0, output: 0, calls: 0, complete: true }, error: "boom" },
    ])).toBe("failed");
    expect(describeEvent(ev(5, "run_resumed", { from_step: "plan", engine: "langgraph" })).text).toContain("plan");
  });
  it("parses SSE frames incrementally", () => {
    const a = `id: 1\ndata: ${JSON.stringify(ev(1, "run_started"))}\n\n: keep-alive\n\nid: 2\ndata: {"id":2,"type":"x"`;
    const first = parseSse(a);
    expect(first.events.map((e) => e.id)).toEqual([1]);
    expect(first.ended).toBe(false);
    const second = parseSse(first.rest + `,"data":{},"created_at":"t"}\n\nevent: end\ndata: {}\n\n`);
    expect(second.events.map((e) => e.id)).toEqual([2]);
    expect(second.ended).toBe(true);
    expect(parseSse("data: {not json}\n\n").events).toEqual([]);
  });
});
