export interface User { username: string; role: "admin" | "user" }
export interface IndexStatus {
  status: string; branch: string; commit_sha: string; files_indexed: number; chunks: number;
  embedding_model: string; last_indexed_at: string | null; error: string;
}
export interface Repo { id: number; owner: string; name: string; default_branch: string; created_at: string; index: IndexStatus | null }
export interface GitHubIssue {
  number: number; title: string; state: string; author: string; labels: string[]; comments: number; html_url: string; created_at: string; /** Present only if the backend includes it. */ body?: string;
}
export interface ToolCallRecord { tool: string; status: string; duration_seconds: number; detail: string }
export interface StageRecord {
  seq: number; step: string; agent: string; status: string; attempt: number;
  started_at: string; finished_at: string; duration_seconds: number | null;
  input_summary: string; output_summary: string; tool_calls: ToolCallRecord[];
  tokens: { input: number; output: number; calls: number; complete: boolean };
  error: string;
}
export interface TestRun {
  seq: number; attempt: number; status: string; exit_code: number | null; tests: Record<string, number>;
  duration_seconds: number; timed_out: boolean; oom_killed: boolean; reason: string | null; container: string; output_tail: string;
}
export interface DiffFile { path: string; status: string; additions: number; deletions: number }
export interface Review {
  approved: boolean; issues_found: string[]; security_concerns: string[]; missing_tests: string[];
  review_summary: string; llm_approved: boolean | null; checks: Record<string, boolean>;
}
export interface Plan {
  issue_summary: string; root_cause: string; relevant_files: string[]; proposed_changes: { file: string; description: string }[];
  test_strategy: string; risks: string[]; acceptance_criteria: string[];
}
export interface Diagnosis { category: string; root_cause: string; instructions: string; files: string[]; used_llm: boolean; repeated: boolean }
export interface RunState {
  run_id: string; owner: string; repo: string; issue_number: number; requested_by: string; status: string; phase: string; error: string;
  default_branch: string; head_commit: string; branch: string; issue: { title?: string; body?: string; html_url?: string; labels?: string[] };
  project: Record<string, unknown>; index: Record<string, unknown>; context: { citation: string; status: string; source: string }[];
  plan: Partial<Plan>; test_runs: TestRun[]; diagnoses: Diagnosis[]; retries_used: number;
  diff: { files?: DiffFile[]; diff?: string; changed_lines?: number; truncated?: boolean }; review: Partial<Review>; review_rounds: number;
  commit_sha: string; pr: { number?: number; html_url?: string; created?: boolean };
  tokens: { input: number; output: number; complete: boolean };
  started_at?: string; finished_at?: string; duration_seconds?: number | null;
  capabilities?: Record<string, unknown>; stages?: StageRecord[]; workflow_engine?: string;
}
export interface RunView {
  id: string; status: string; phase: string; issue_number: number; repository_id: number | null;
  created_at: string; updated_at: string; finished_at: string | null; state: RunState;
}
export interface RunSummary {
  id: string; status: string; phase: string; issue_number: number; created_at: string; owner: string; repo: string;
  title: string; requested_by: string; retries_used: number;
  duration_seconds?: number | null; tokens?: { input: number; output: number; complete: boolean }; error?: string; workflow_engine?: string;
}
export interface RunEvent { id: number; type: string; data: Record<string, unknown>; created_at: string }
export interface SearchHit {
  citation: string; file_path: string; start_line: number; end_line: number; score: number; language: string; chunk_type: string;
  function_name: string; class_name: string; text_as_indexed: string;
}
export interface PullRequest { id: number; run_id: string; number: number | null; url: string; branch: string; created_at: string; repo: string; issue_number: number; title: string }
export interface Aggregate {
  n_tasks: number; issue_resolution_rate: number | null; tests_passing_rate: number | null; first_attempt_success_rate: number | null;
  avg_retries: number | null; reviewer_acceptance_rate: number | null; avg_execution_seconds: number | null;
  avg_input_tokens: number | null; avg_output_tokens: number | null; avg_cost_usd: number | null;
  unrelated_modification_rate: number | null; avg_unrelated_files: number | null; sandbox_failure_rate: number | null;
  tests_passing_ci95: number[] | null; issue_resolution_ci95: number[] | null;
}
export interface ReportSummary {
  name: string; markdown: string | null; generated_at_utc: string; runner: { name: string; kind: string; description: string };
  executor: string; n_tasks: number; aggregate: Aggregate;
}
export interface ReportTask {
  task_id: string; category: string; difficulty: string; regression: { status: string }; hidden: { status: string };
  reviewer_approved: boolean | null; retries_used: number | null; unrelated_files: string[]; violations: string[];
}
export interface ReportFull {
  generated_at_utc: string; runner: { name: string; kind: string; description: string; has_reviewer: boolean };
  executor: { name: string; isolation: string }; aggregate: Aggregate; tasks: ReportTask[]; caveats: string[];
}
export interface SettingsView {
  llm_model?: string; embedding_model?: string; embedding_dimension?: number; workflow_engine?: string;
  gemini_key_configured?: boolean; github_token_configured?: boolean; max_retries?: number; langsmith_tracing?: boolean;
  docker: { available: boolean; detail: string }; registration_open: boolean;
}
