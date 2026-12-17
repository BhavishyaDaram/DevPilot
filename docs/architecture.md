# DevPilot architecture (Milestone 1)

Modular monolith: `backend/app/{agents,orchestration,tools,sandbox,evaluation,database,api,core,services}`.
Only `core`, `database`, `api/health`, and `services/llm` are implemented so far; the rest are empty packages reserved for later milestones.

Key decision: agents depend on `LLMProvider` (services/llm/base.py), never on a vendor SDK, so Gemini can be swapped without touching agent code.

## Milestone 2: repository intelligence tools (`backend/app/tools/`)

| Module | Tools |
|---|---|
| `base.py` | `ToolError`, `resolve_in_workspace` (rejects `..`, absolute paths, NUL bytes, symlink escapes, `.git`) |
| `repository.py` | `clone_repository`, `list_files`, `read_file`, `search_code`, `detect_project_type`, `inspect_repository` |
| `relevance.py` | `find_relevant_files` (deterministic term/identifier/path scoring, no LLM) |
| `github_tools.py` | `GitHubClient`, `fetch_issue`, `fetch_repository_metadata` |

Decisions and honest limitations:
- **Stdlib only.** Tools call the `git` CLI via argument lists (no shell) instead of GitPython, use `urllib` instead of an HTTP library, and return dataclasses/dicts, so they are testable without installing dependencies. Pydantic schemas will wrap them at the API/LangGraph boundary. Search is pure Python; ripgrep and tree-sitter are not used yet.
- **Clone safety:** only `https://github.com/<owner>/<repo>` is accepted (local paths only with `allow_local=True`, for tests); `--` precedes the URL; the token travels via git env config, so it is not in argv or `.git/config`; a failed clone removes its own run directory.
- **Untrusted content:** issue text and README are data. `find_relevant_files` only mines terms from them. Nothing in a cloned repo is executed; `suggested_test_command` is only a suggestion for the Docker runner.
- **Not implemented yet:** `get_git_diff`, file-editing and git-write tools (Milestone 4), GitHub API retries, REST endpoints for these tools, rate limiting. A user-supplied regex in `search_code` has no ReDoS protection yet.

## Milestones 5-6: sandbox and debugging loop
- `sandbox/policies.py` (validated limits, `docker run` argv builder), `sandbox/docker_manager.py` (injectable CLI wrapper, bounded capture), `sandbox/execution.py` (copy -> run -> classify -> always clean up), `tools/test_runner.py` (detect framework, fixed argv, `execute_tests`, `collect_test_results`, `get_test_logs`).
- `agents/debugger.py`: deterministic `analyze_failure` (backend decides if the Coder can fix it) + LLM `diagnose` (logs treated as untrusted, JSON validated, safe fallback).
- `orchestration/routing.py` (pure `next_step`) and `orchestration/debug_loop.py` (test -> debug -> code -> test, max 3 retries = 4 runs, stops on environment/sandbox errors, coder crash, no code change, or time budget).
- The Coder is only an interface (`Coder.apply(CoderTask)`); the real Coder agent, planner, LangGraph wiring, DB persistence and reviewer are not implemented yet.

## Storage and RAG (PostgreSQL + pgvector)

```
GitHub issue --> build_query --> VectorService.search(repo_id, filters) --> rerank --> citations
                                       |                                         |
                              PostgreSQL code_chunks                     verify_chunks(): re-read the
                              (pgvector, cosine, HNSW)                   REAL file; indexed text is only a pointer
                                       ^
RepositoryIndexer --> scan_repository (skips binaries/generated/deps/secrets) --> chunk_file (ast / tree-sitter / windows)
        |
        +-- PostgresMetadataStore: per-file hashes -> only added/modified/deleted files are re-embedded
```
- **One PostgreSQL database** holds relational metadata (`migrations/0001_init.sql`) and vectors (`migrations/0002_pgvector.sql`). Forward-only SQL migrations with checksums: `python -m app.database.migrate`.
- **Isolation:** `code_chunks` rows are keyed by `(repository_id, id)` with a foreign key; every statement is scoped by `repository_id`; filter keys are whitelisted; values are bound parameters; `VectorService` additionally refuses any result tagged for another repository.
- **Test doubles (not used at runtime):** `rag/testing.py:InMemoryVectorStore` and `database/sqlite_testing.py:SqliteMetadataStore` implement the same interfaces so logic is testable without a server. The same contract suites run against real PostgreSQL when `DEVPILOT_TEST_DATABASE_URL` points at a disposable database whose name contains `test`.
- **Embeddings:** `GeminiEmbedder` (batching, backoff on 429/503, dimension check) is configured separately from the chat LLM; `HashingEmbedder` is an offline lexical stand-in for tests and is NOT semantic.
- **Chunking:** Python via stdlib `ast`; Markdown by heading; other languages via Tree-sitter when `tree-sitter-language-pack` is installed (unverified here), else line windows.
