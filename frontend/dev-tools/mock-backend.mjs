// Minimal mock of the DevPilot backend contract, used only to exercise the UI locally.
import http from "node:http";
const PORT = 8000;
const now = Date.now();
const iso = (msAgo) => new Date(now - msAgo).toISOString();
const H = 3600e3, D = 24 * H;
const tok = { input: 18420, output: 3310, complete: true };
const log = [];

const repos = [
  { id: 1, owner: "bhavishya", name: "demo-api", default_branch: "main", created_at: iso(12 * D), index: { status: "ready", branch: "main", commit_sha: "9f3c2ab81d04e7f55b9aa31c0d2e8841b7c6d9ee", files_indexed: 142, chunks: 1380, embedding_model: "gemini-embedding-001", last_indexed_at: iso(3 * H), error: "" } },
  { id: 2, owner: "bhavishya", name: "docmind", default_branch: "main", created_at: iso(5 * D), index: { status: "indexing", branch: "main", commit_sha: "11aa22bb33cc", files_indexed: 31, chunks: 210, embedding_model: "gemini-embedding-001", last_indexed_at: iso(60e3), error: "" } },
  { id: 3, owner: "bhavishya", name: "legacy-tools", default_branch: "master", created_at: iso(2 * D), index: { status: "failed", branch: "master", commit_sha: "", files_indexed: 0, chunks: 0, embedding_model: "gemini-embedding-001", last_indexed_at: null, error: "Embedding API quota exceeded (429). Retry after the quota resets." } },
  { id: 4, owner: "bhavishya", name: "fresh-repo", default_branch: "main", created_at: iso(1 * H), index: null },
];

const stage = (seq, step, agent, status, attempt, dur, extra = {}) => ({ seq, step, agent, status, attempt, started_at: iso(900e3 - seq * 60e3), finished_at: status === "running" ? "" : iso(900e3 - seq * 60e3 - dur * 1000), duration_seconds: status === "running" ? null : dur, input_summary: extra.in ?? "", output_summary: extra.out ?? "", tool_calls: extra.tools ?? [], tokens: extra.tokens ?? { input: 0, output: 0, calls: 0, complete: true }, error: extra.error ?? "" });

const DIFF = `diff --git a/app/validators.py b/app/validators.py
index 3b1c2d4..8e9f0a1 100644
--- a/app/validators.py
+++ b/app/validators.py
@@ -1,9 +1,16 @@
 import re
+from typing import Optional

 EMAIL_RE = re.compile(r"^[^@\\s]+@[^@\\s]+\\.[a-z]{2,}$", re.I)


-def is_valid_email(value):
-    return "@" in value
+def is_valid_email(value: Optional[str]) -> bool:
+    """Return True only for a well-formed email address."""
+    if not value or len(value) > 254:
+        return False
+    return bool(EMAIL_RE.match(value.strip()))
+
+
+class ValidationError(Exception):
+    pass
 
 
 def normalize(value):
@@ -30,4 +37,4 @@ def slugify(text):
     text = text.lower()
-    return text.replace(" ", "-")
+    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")
diff --git a/tests/test_validators.py b/tests/test_validators.py
new file mode 100644
--- /dev/null
+++ b/tests/test_validators.py
@@ -0,0 +1,8 @@
+from app.validators import is_valid_email
+
+
+def test_rejects_missing_domain():
+    assert not is_valid_email("user@")
+
+
+def test_accepts_plain_address():
+    assert is_valid_email("a@b.io")
`;

function stateFor(id, o) {
  return { run_id: id, owner: "bhavishya", repo: "demo-api", issue_number: o.issue, requested_by: "bhavishya", status: o.status, phase: o.phase, error: o.error ?? "", default_branch: "main", head_commit: "9f3c2ab81d04", branch: o.branch ?? `devpilot/issue-${o.issue}`,
    issue: { title: o.title, body: "Emails like `user@` are accepted.", html_url: `https://github.com/bhavishya/demo-api/issues/${o.issue}`, labels: ["bug", "validation"] },
    project: {}, index: {}, context: [{ citation: "app/validators.py:1-24", status: "used", source: "semantic" }, { citation: "tests/test_api.py:10-40", status: "used", source: "semantic" }],
    plan: o.plan ?? {}, test_runs: o.tests ?? [], diagnoses: o.diag ?? [], retries_used: o.retries ?? 0, diff: o.diff ?? {}, review: o.review ?? {}, review_rounds: o.rounds ?? 0, commit_sha: o.commit ?? "", pr: o.pr ?? {}, tokens: tok,
    duration_seconds: o.dur ?? null, workflow_engine: "langgraph", stages: o.stages ?? [] };
}
const PLAN = { issue_summary: "Email validation accepts malformed addresses such as 'user@'.", root_cause: "is_valid_email only checks for the presence of an '@' character.", relevant_files: ["app/validators.py"], proposed_changes: [{ file: "app/validators.py", description: "Validate with a stricter regular expression and handle None/overlong input." }, { file: "tests/test_validators.py", description: "Add regression tests for malformed and valid addresses." }], test_strategy: "Run the pytest suite; add two focused regression tests.", risks: ["Stricter validation could reject unusual but legal addresses."], acceptance_criteria: ["'user@' is rejected", "'a@b.io' is accepted", "Existing tests still pass"] };
const TESTS = [
  { seq: 0, attempt: 0, status: "failed", exit_code: 1, tests: { passed: 11, failed: 2, errors: 0 }, duration_seconds: 8.4, timed_out: false, oom_killed: false, reason: "2 tests failed: assertions on slugify output did not match.", container: "dp-sandbox-3fa91c27be", output_tail: "============ test session starts ============\ncollected 13 items\n\ntests/test_validators.py ..F.F\n\n=================== FAILURES ===================\n___ test_slugify_collapses_symbols ___\n    assert slugify('A  B!!') == 'a-b'\nE   AssertionError: assert 'a--b--' == 'a-b'\n\n2 failed, 11 passed in 8.41s" },
  { seq: 1, attempt: 1, status: "passed", exit_code: 0, tests: { passed: 13, failed: 0, errors: 0 }, duration_seconds: 7.9, timed_out: false, oom_killed: false, reason: null, container: "dp-sandbox-71be09ad44", output_tail: "============ test session starts ============\ncollected 13 items\n\ntests/test_validators.py .............\n\n13 passed in 7.90s" },
];
const DIAG = [{ category: "assertion_error", root_cause: "slugify() replaces single spaces only, so repeated symbols leave duplicate dashes.", instructions: "Collapse runs of non-alphanumerics into one dash and strip leading/trailing dashes.", files: ["app/validators.py"], used_llm: true, repeated: false }];
const REVIEW = { approved: true, issues_found: ["Consider documenting the 254-character limit."], security_concerns: [], missing_tests: ["No test for whitespace-padded input."], review_summary: "The change is focused and correct. Regression tests cover the reported case. One minor documentation gap.", llm_approved: true, checks: { tests_passed: true, only_planned_files_changed: true, no_secrets_in_diff: true, diff_within_size_limit: true, tests_added: true } };
const FULLSTAGES = [
  stage(0, "acquire", "GitHub", "completed", 1, 2.1, { out: "Cloned main at 9f3c2ab8" }),
  stage(1, "analyze", "RAG", "completed", 1, 3.4, { out: "Retrieved 12 code chunks" , tools: [{ tool: "semantic_search", status: "ok", duration_seconds: 0.8, detail: "email validation" }, { tool: "read_file", status: "ok", duration_seconds: 0.1, detail: "app/validators.py" }] }),
  stage(2, "plan", "Planner", "completed", 1, 6.2, { in: "Issue #12 plus 12 chunks", out: "Plan with 2 proposed changes", tokens: { input: 5200, output: 640, calls: 1, complete: true } }),
  stage(3, "branch", "Git", "completed", 1, 0.4, { out: "devpilot/issue-12" }),
  stage(4, "code", "Coder", "completed", 1, 14.8, { in: "Plan + files", out: "Edited 2 files", tools: [{ tool: "write_file", status: "ok", duration_seconds: 0.1, detail: "app/validators.py" }, { tool: "write_file", status: "ok", duration_seconds: 0.1, detail: "tests/test_validators.py" }], tokens: { input: 6100, output: 1400, calls: 2, complete: true } }),
  stage(5, "validate", "Docker sandbox", "failed", 1, 8.4, { out: "2 failed, 11 passed", error: "Tests failed (exit 1)" }),
  stage(6, "validate", "Debugger", "completed", 1, 4.1, { out: "Diagnosed assertion_error", tokens: { input: 2100, output: 300, calls: 1, complete: true } }),
  stage(7, "code", "Coder", "completed", 2, 9.7, { out: "Edited app/validators.py", tools: [{ tool: "write_file", status: "ok", duration_seconds: 0.1, detail: "app/validators.py" }, { tool: "run_lint", status: "rejected", duration_seconds: 0.2, detail: "line too long" }] }),
  stage(8, "validate", "Docker sandbox", "completed", 2, 7.9, { out: "13 passed" }),
  stage(9, "review", "Reviewer", "completed", 1, 5.3, { out: "Approved", tokens: { input: 3400, output: 520, calls: 1, complete: true } }),
];
const ev = (id, type, data, msAgo) => ({ id, type, data, created_at: iso(msAgo) });
const EV1 = [ev(1, "run_created", { repository: "bhavishya/demo-api", issue: 12 }, 900e3), ev(2, "run_started", { engine: "langgraph" }, 899e3), ev(3, "issue_fetched", { title: "Email validation accepts 'user@'" }, 897e3), ev(4, "repository_cloned", { branch: "main", commit: "9f3c2ab81d04" }, 895e3), ev(5, "retrieval", { chunks: [1, 2, 3] }, 890e3), ev(6, "plan_created", { summary: "Stricter regex + regression tests" }, 880e3), ev(7, "branch_created", { branch: "devpilot/issue-12" }, 879e3), ev(8, "code_applied", { files: ["app/validators.py", "tests/test_validators.py"] }, 860e3), ev(9, "tests_finished", { status: "failed", exit_code: 1, attempt: 0 }, 850e3), ev(10, "loop_diagnosis", { category: "assertion_error", repeated: false }, 845e3), ev(11, "code_applied", { files: ["app/validators.py"] }, 830e3), ev(12, "tests_finished", { status: "passed", exit_code: 0, attempt: 1 }, 820e3), ev(13, "review_finished", { round: 1, approved: true }, 810e3), ev(14, "awaiting_approval", {}, 800e3)];

const R = {};
const mk = (id, o, events) => { R[id] = { id, status: o.status, phase: o.phase, issue_number: o.issue, repository_id: 1, created_at: iso(o.ago), updated_at: iso(o.ago - 1e5), finished_at: null, state: stateFor(id, o), events }; };
mk("a1b2c3d4e5f6", { issue: 12, title: "Email validation accepts 'user@'", status: "awaiting_approval", phase: "approval", ago: 15 * 60e3, plan: PLAN, tests: TESTS, diag: DIAG, retries: 1, diff: { files: [{ path: "app/validators.py", status: "modified", additions: 12, deletions: 3 }, { path: "tests/test_validators.py", status: "added", additions: 8, deletions: 0 }], diff: DIFF, changed_lines: 23, truncated: false }, review: REVIEW, rounds: 0, dur: 62.8, stages: FULLSTAGES }, EV1);
mk("f7e8d9c0b1a2", { issue: 14, title: "Add pagination to /users endpoint", status: "running", phase: "code", ago: 90e3, plan: { ...PLAN, issue_summary: "The /users endpoint returns every row at once.", root_cause: "No limit/offset parameters.", proposed_changes: [{ file: "app/routes/users.py", description: "Add limit and offset query params." }] }, stages: FULLSTAGES.slice(0, 4).concat([stage(4, "code", "Coder", "running", 1, 0, { in: "Plan + files" })]) }, EV1.slice(0, 7));
mk("0a9b8c7d6e5f", { issue: 9, title: "Crash when config file is empty", status: "tests_failed", phase: "validate", ago: 5 * H, error: "Tests still failing after 3 debug retries (exit 1).", plan: PLAN, tests: [TESTS[0], { ...TESTS[0], seq: 1, attempt: 1, tests: { passed: 10, failed: 3, errors: 0 }, timed_out: true, reason: "Execution exceeded the time limit." }], diag: DIAG, retries: 3, stages: FULLSTAGES.slice(0, 6), dur: 131 }, EV1.slice(0, 10));
mk("11223344aabb", { issue: 7, title: "Update README install steps", status: "completed", phase: "approval", ago: 1 * D + 2 * H, plan: PLAN, tests: [TESTS[1]], retries: 0, diff: { files: [{ path: "README.md", status: "modified", additions: 4, deletions: 1 }], diff: "diff --git a/README.md b/README.md\n--- a/README.md\n+++ b/README.md\n@@ -1,3 +1,6 @@\n # demo-api\n-Run `pip install .`\n+## Install\n+\n+Run `pip install -e .[dev]`\n", changed_lines: 5 }, review: REVIEW, pr: { number: 21, html_url: "https://github.com/bhavishya/demo-api/pull/21", created: true }, dur: 48, stages: FULLSTAGES.slice(0, 3) }, EV1);
const olds = [[3, "completed"], [3, "completed"], [4, "tests_failed"], [5, "completed"], [6, "failed"], [6, "completed"], [8, "completed"], [9, "review_rejected"], [10, "completed"]];
olds.forEach(([d, st], i) => mk(`old${i}00000000`.slice(0, 12), { issue: 30 + i, title: `Historic task ${i + 1}`, status: st, phase: st === "completed" ? "approval" : "validate", ago: d * D + i * H, retries: i % 3, dur: 40 + i * 9, error: st === "failed" ? "LLM request timed out" : "" }, []));

const summary = (r) => ({ id: r.id, status: r.status, phase: r.phase, issue_number: r.issue_number, created_at: r.created_at, owner: r.state.owner, repo: r.state.repo, title: r.state.issue.title, requested_by: "bhavishya", retries_used: r.state.retries_used, duration_seconds: r.state.duration_seconds, tokens: tok, error: r.state.error, workflow_engine: "langgraph" });
const view = (r) => { const { events, ...v } = r; return v; };

const issues = [12, 14, 15, 16, 17].map((n, i) => ({ number: n, title: ["Email validation accepts 'user@'", "Add pagination to /users endpoint", "Rate limiter ignores X-Forwarded-For", "Typo in error message for missing token", "Document environment variables"][i], state: "open", author: ["alice", "bob", "carol", "alice", "dan"][i], labels: [["bug"], ["enhancement", "api"], ["bug", "security"], ["good first issue"], ["docs"]][i], comments: i * 2, html_url: `https://github.com/bhavishya/demo-api/issues/${n}`, created_at: iso((i + 1) * D) }));
const hits = [
  { citation: "app/validators.py:1-24", file_path: "app/validators.py", start_line: 1, end_line: 24, score: 0.873, language: "python", chunk_type: "function", function_name: "is_valid_email", class_name: "", text_as_indexed: 'import re\n\nEMAIL_RE = re.compile(r"^[^@\\s]+@[^@\\s]+\\.[a-z]{2,}$", re.I)\n\n\ndef is_valid_email(value: str) -> bool:\n    """Return True only for a well-formed email address."""\n    if not value or len(value) > 254:\n        return False\n    return bool(EMAIL_RE.match(value.strip()))\n' },
  { citation: "src/forms/signup.ts:40-62", file_path: "src/forms/signup.ts", start_line: 40, end_line: 62, score: 0.612, language: "typescript", chunk_type: "method", function_name: "validate", class_name: "SignupForm", text_as_indexed: "validate(values: FormValues): Errors {\n  const errors: Errors = {};\n  if (!/^\\S+@\\S+$/.test(values.email)) {\n    errors.email = \"Invalid email\"; // TODO: stricter\n  }\n  return errors;\n}\n" },
  { citation: "README.md:5-12", file_path: "README.md", start_line: 5, end_line: 12, score: 0.401, language: "markdown", chunk_type: "doc", function_name: "", class_name: "", text_as_indexed: "## Validation\n\nEmails are validated in `app/validators.py`." },
];
const agg = (k) => ({ n_tasks: 20, issue_resolution_rate: 0.55 + k, tests_passing_rate: 0.7 + k, first_attempt_success_rate: 0.35 + k, avg_retries: 1.2, reviewer_acceptance_rate: 0.8, avg_execution_seconds: 84.3, avg_input_tokens: 21400, avg_output_tokens: 3900, avg_cost_usd: 0.0123, unrelated_modification_rate: 0.1, avg_unrelated_files: 0.15, sandbox_failure_rate: 0.05, tests_passing_ci95: [0.5 + k, 0.86 + k], issue_resolution_ci95: [0.33 + k, 0.75 + k] });
const reports = [{ name: "gemini-docker-20260301", markdown: "# DevPilot benchmark\n\nRunner: gemini\nTasks: 20\n\n| metric | value |\n|---|---|\n| resolved | 55% |", generated_at_utc: iso(2 * D), runner: { name: "gemini", kind: "llm", description: "Full multi-agent pipeline" }, executor: "docker", n_tasks: 20, aggregate: agg(0) }, { name: "noop-docker-20260228", markdown: null, generated_at_utc: iso(4 * D), runner: { name: "noop", kind: "baseline", description: "Makes no changes (lower bound)" }, executor: "docker", n_tasks: 20, aggregate: { ...agg(-0.5), issue_resolution_rate: 0, avg_cost_usd: null, issue_resolution_ci95: null, tests_passing_ci95: null } }];
const full = (s) => ({ generated_at_utc: s.generated_at_utc, runner: { ...s.runner, has_reviewer: true }, executor: { name: s.executor, isolation: "no network, non-root" }, aggregate: s.aggregate, caveats: ["Only 20 synthetic tasks; confidence intervals are wide.", "Cost is estimated from list prices."], tasks: Array.from({ length: 6 }, (_, i) => ({ task_id: `py-bug-0${i + 1}`, category: ["bugfix", "feature"][i % 2], difficulty: ["easy", "medium", "hard"][i % 3], regression: { status: i === 4 ? "failed" : "passed" }, hidden: { status: i === 4 || i === 2 ? "failed" : "passed" }, reviewer_approved: i === 4 ? false : i === 5 ? null : true, retries_used: i === 5 ? null : i % 3, unrelated_files: i === 2 ? ["setup.cfg", "docs/index.md"] : [], violations: i === 4 ? ["Modified test files", "Diff exceeded size limit"] : [] })) });

const send = (res, code, body) => { res.writeHead(code, { "content-type": "application/json" }); res.end(JSON.stringify(body)); };
const body = (req) => new Promise((r) => { let b = ""; req.on("data", (c) => (b += c)); req.on("end", () => { try { r(JSON.parse(b || "{}")); } catch { r({}); } }); });

http.createServer(async (req, res) => {
  const url = new URL(req.url, "http://x");
  const p = url.pathname.replace(/^\/api/, "");
  log.push(`${req.method} ${p}`);
  if (process.env.MOCK_VERBOSE) console.log(req.method, p);
  if (p === "/__log") return send(res, 200, log);
  if (req.method === "POST" && p === "/auth/login") { const b = await body(req); return b.password === "wrongpass" ? send(res, 401, { detail: "Incorrect username or password" }) : send(res, 200, { access_token: "tok", username: b.username, role: "admin" }); }
  if (req.method === "POST" && p === "/auth/register") return send(res, 200, { username: "x", role: "admin" });
  if (p === "/auth/me") return req.headers.authorization === "Bearer tok" ? send(res, 200, { username: "bhavishya", role: "admin" }) : send(res, 401, { detail: "no" });
  if (p === "/repositories" && req.method === "GET") return send(res, 200, repos);
  if (p === "/repositories" && req.method === "POST") { const b = await body(req); return b.name === "missing" ? send(res, 404, { detail: "Repository not found on GitHub" }) : send(res, 200, { id: 9, owner: b.owner, name: b.name, default_branch: "main", created_at: iso(0), index: null }); }
  let m;
  if ((m = p.match(/^\/repositories\/(\d+)$/)) && req.method === "DELETE") return send(res, 200, { ok: true });
  if ((m = p.match(/^\/repositories\/(\d+)\/issues$/))) return send(res, 200, issues);
  if ((m = p.match(/^\/repositories\/(\d+)\/index$/))) return send(res, 200, repos[0]);
  if ((m = p.match(/^\/repositories\/(\d+)\/search$/))) return send(res, 200, hits);
  if (p === "/runs" && req.method === "GET") return send(res, 200, Object.values(R).map(summary));
  if (p === "/runs" && req.method === "POST") return send(res, 200, view(R["f7e8d9c0b1a2"]));
  if ((m = p.match(/^\/runs\/([^/]+)\/events$/))) return R[m[1]] ? send(res, 200, R[m[1]].events) : send(res, 404, { detail: "nf" });
  if ((m = p.match(/^\/runs\/([^/]+)\/stream$/))) {
    const r = R[m[1]]; if (!r) return send(res, 404, { detail: "nf" });
    res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache" });
    const after = Number(url.searchParams.get("after") ?? 0);
    r.events.filter((e) => e.id > after).forEach((e) => res.write(`id: ${e.id}\ndata: ${JSON.stringify(e)}\n\n`));
    if (r.status !== "running") { res.write("event: end\ndata: {}\n\n"); return res.end(); }
    const t = setInterval(() => {
      const id = r.events.length + 1;
      const e = id % 2 ? ev(id, "code_applied", { files: ["app/routes/users.py"] }, 0) : ev(id, "stage_started", { agent: "Coder", step: "code", attempt: 1 }, 0);
      r.events.push(e); res.write(`id: ${e.id}\ndata: ${JSON.stringify(e)}\n\n`);
    }, 2500);
    req.on("close", () => clearInterval(t)); return;
  }
  if ((m = p.match(/^\/runs\/([^/]+)\/(approve|reject|resume)$/))) { log.push(`ACTION ${m[2]} ${JSON.stringify(await body(req))}`); return send(res, 200, view(R[m[1]])); }
  if ((m = p.match(/^\/runs\/([^/]+)$/))) return R[m[1]] ? send(res, 200, view(R[m[1]])) : send(res, 404, { detail: "Run not found" });
  if (p === "/pull-requests") return send(res, 200, [{ id: 1, run_id: "11223344aabb", number: 21, url: "https://github.com/bhavishya/demo-api/pull/21", branch: "devpilot/issue-7", created_at: iso(1 * D), repo: "bhavishya/demo-api", issue_number: 7, title: "Update README install steps" }, { id: 2, run_id: "old0", number: 17, url: "https://github.com/bhavishya/demo-api/pull/17", branch: "devpilot/issue-30", created_at: iso(3 * D), repo: "bhavishya/demo-api", issue_number: 30, title: "Fix timezone parsing in scheduler" }]);
  if (p === "/evaluation/reports") return send(res, 200, reports);
  if ((m = p.match(/^\/evaluation\/reports\/(.+)$/))) { const s = reports.find((x) => x.name === decodeURIComponent(m[1])); return s ? send(res, 200, full(s)) : send(res, 404, { detail: "nf" }); }
  if (p === "/settings") return send(res, 200, { llm_model: "gemini-2.5-flash", embedding_model: "gemini-embedding-001", embedding_dimension: 768, workflow_engine: "langgraph", gemini_key_configured: true, github_token_configured: true, max_retries: 3, langsmith_tracing: false, docker: { available: true, detail: "" }, registration_open: false });
  send(res, 404, { detail: `No mock for ${req.method} ${p}` });
}).listen(PORT, "127.0.0.1", () => console.log("mock backend on", PORT));
