# DevPilot - Autonomous AI Software Engineering Agent

DevPilot takes a **GitHub issue**, understands the repository through **RAG over PostgreSQL + pgvector**, plans a fix, edits the code, runs the tests **inside an isolated Docker sandbox**, debugs and retries (max 3), has an **independent Reviewer** inspect the real diff, and then **waits for your explicit approval** before it pushes a branch and opens a **GitHub pull request**. It never merges and never pushes to the default branch.

> **Honest status:** this project was built and tested in an offline environment (no network, no Docker, no PostgreSQL, no Gemini key). Everything that could be verified there was; everything else is clearly listed in [Verification status](#verification-status). Please run the checks on your machine (the setup guide tells you exactly how) before relying on it.

## Features
- **Agents** (Planner, Coder, Debugger, Reviewer) coordinated by a Supervisor workflow with shared typed state, persisted after every step.
- **Repository-aware RAG**: Tree-sitter/`ast` chunking with line numbers, Gemini embeddings, pgvector storage, incremental re-indexing, per-repository isolation, reranking, and **live-file verification** (the repository, not the vector store, is the source of truth).
- **Docker sandbox**: no network, non-root, CPU/memory/PID limits, timeouts, read-only root filesystem, private workspace copy, no host fallback.
- **Bounded debug loop**: test -> analyse failure -> RAG -> diagnosis -> Coder -> retest, max 3 retries, stops on environment failures, no-op fixes and time budget.
- **Independent review**: the Reviewer sees only the issue, the Planner's criteria, the real diff and real test output; backend checks (secrets, protected files, unrelated changes, missing tests, tests not passed) can only make the verdict *stricter*.
- **Human approval gate**: the only code path that pushes or opens a PR re-verifies tests, review and that the code is byte-identical to what was reviewed.
- **React dashboard** (13 pages) with live progress over Server-Sent Events.
- **Benchmark**: 20 reproducible bug-fix tasks with hidden tests and private reference patches, plus a metrics/report framework (JSON + Markdown).
- **Auth**: scrypt password hashing, HS256 tokens, roles, rate limiting, backend-enforced object-level authorisation.

## Verification status
| Area | How it was verified here | Needs your machine |
|---|---|---|
| Tools, sandbox policy/classification, debug loop, agents, workflow, approval gate, RAG logic, auth, service layer, benchmark harness | **338 backend tests: 309 passed, 29 skipped, 0 failed** (scripted LLM, real git repos, simulated GitHub) | - |
| PostgreSQL + pgvector (`PostgresMetadataStore`, `PgVectorStore`, migrations) | SQL structure, parameterisation, scoping, migration logic tested with a fake connection; schema/dimension consistency checked | Run the opt-in contract tests against a real DB (`DEVPILOT_TEST_DATABASE_URL`, runs automatically in CI) |
| Docker isolation | Command line (flags) fully unit-tested; **no container was started** | `python -m unittest tests.test_sandbox_docker_integration` |
| Gemini LLM + embeddings | Client logic tested with fakes (batching, backoff, dimension checks) | Needs your API key |
| GitHub | Client tested against a simulated API; push tested against a local git remote | Needs your token + a test repo |
| FastAPI routes | Statically checked (auth on every route, service methods exist); service layer tested directly | `/health/*` tests run once FastAPI is installed |
| LangGraph | Wiring logic tested with a stand-in `StateGraph`; **real `langgraph` not executed** (default engine is `native`) | Optional |
| React frontend | Strict `tsc` against typed stubs, esbuild bundle, 9 unit tests (vitest-API shim), server-render smoke test | `npm run build`, `npm test` |
| Benchmark | All 20 tasks validated by actually running their tests; `noop` and `oracle` baselines executed (see below) | Run the `agent` runner with Docker + Gemini |

## Technology stack
| Layer | Technology | Notes |
|---|---|---|
| Frontend | React 18 + TypeScript + Vite + Tailwind CSS + React Router + Axios | SSE via `fetch` streaming |
| Backend | Python 3.11+ / FastAPI / Pydantic | |
| Orchestration | LangGraph (adapter) + native engine | native engine is the tested default |
| LLM / embeddings | Google Gemini (`google-genai`) | embeddings configured separately, 768 dims |
| Database | PostgreSQL 16 + **pgvector** (HNSW, cosine) | plain SQL migrations |
| RAG | custom retrieval pipeline (+ LangChain `BaseRetriever` adapter) | adapter untested |
| Parsing | stdlib `ast` for Python; Tree-sitter (optional) for other languages | Tree-sitter path untested |
| Git | `git` CLI via argument lists | **deviation:** GitPython is not used |
| Execution | Docker sandbox | |
| Source control | GitHub REST API (fine-grained token) | |
| Testing | `unittest`-style tests (run by pytest or unittest), Vitest | |
| Monitoring | LangSmith optional | only traces LangGraph/LangChain runs |

## Architecture
```
 React (Vite) ──HTTP/SSE──> FastAPI ──> AppService (auth, authorisation, rate limits)
                                           │
                              Pipeline (Supervisor, shared RunState, events)
      ┌──────────┬───────────┬──────────┬──────────┴───┬──────────────┐
   Planner     Coder     Debugger    Reviewer      Docker sandbox   GitHub API
      └────┬─────┴───────────┴──────────┘            (tests only)    (issue, push, PR)
           │ RAG: Retriever ─ verify against live files
   PostgreSQL ── runs/events/approvals/PRs ── code_chunks (pgvector)
```

### Agent workflow
```
issue ─> clone ─> inspect + incremental index ─> Planner (RAG) ─> validate plan ─> branch
      ─> Coder ─> Docker tests ──passed──> Reviewer ──approved──> [HUMAN APPROVAL] ─> commit ─> push devpilot/* ─> PR
                     │ failed                  │ rejected (1 rework round)
                     └─> Debugger (RAG) ─> Coder (max 3 retries)      └─> stop (review_rejected)
```
Stops early (no PR possible) on: tests not passing after 3 retries, environment/dependency failures, sandbox errors, Coder crash, no-op fix, review rejected.

### RAG architecture
`RepositoryIndexer` -> `scan_repository` (skips binaries, generated files, dependency folders, secrets) -> `chunk_file` (functions/classes/methods with exact line ranges; small functions never split; duplicates collapse) -> `GeminiEmbedder` (batched, backoff) -> `PgVectorStore` (`code_chunks`, metadata: repository_id, repository_name, branch, file_path, programming_language, chunk_type, function_name, class_name, start_line, end_line, content_hash). Per-file hashes make re-indexing incremental (modified/deleted/new). Retrieval: issue -> query -> repository-scoped vector search -> rerank (lexical, symbol and path boosts, test demotion) -> per-file cap -> **verification against the current file** before any agent uses it.

## Folder structure
```
DevPilot/
├── backend/
│   ├── app/{agents,api,core,database,evaluation,orchestration,rag,sandbox,services,tools}/ main.py
│   ├── migrations/            0001_init.sql  0002_pgvector.sql  0003_users.sql
│   ├── tests/                 unit + integration tests
│   ├── requirements.txt  requirements-optional.txt  Dockerfile
├── frontend/                  React + TypeScript + Vite + Tailwind (src/{pages,components,lib}, tests)
├── benchmarks/
│   ├── sample_repos/          20 buggy repos (the only thing an agent sees)
│   ├── bug_cases/             issue text + metadata
│   ├── hidden_tests/          acceptance tests + reference patches (private)
│   ├── authoring/             generator;  manifest.json (integrity hashes)
│   └── results/               reports from real runs
├── infra/{docker-compose.yml, docker/python-sandbox.Dockerfile}
├── scripts/                   setup.sh db_up.sh build_sandbox.sh start_backend.sh start_frontend.sh
├── docs/                      architecture.md security.md evaluation.md api.md
├── .github/workflows/ci.yml   .env.example   README.md
```

## Installation (macOS)
Step-by-step instructions for beginners are in **DevPilot_Setup_Guide.docx**. Short version:
```bash
./scripts/setup.sh                 # venv, backend deps, .env with a generated JWT_SECRET, frontend deps
# edit .env: set GEMINI_API_KEY and GITHUB_TOKEN
open -a Docker                     # start Docker Desktop, wait until it is running
./scripts/build_sandbox.sh         # build the test-sandbox image
./scripts/db_up.sh                 # PostgreSQL + pgvector in Docker, then apply migrations
./scripts/start_backend.sh         # terminal 1 -> http://127.0.0.1:8000/health
./scripts/start_frontend.sh        # terminal 2 -> http://localhost:5173
```

## Environment configuration (`.env` at the project root)
| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection (default matches `infra/docker-compose.yml`) |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | chat model |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION` | embeddings; dimension must stay **768** (matches `vector(768)`) |
| `GITHUB_TOKEN` | fine-grained token, **backend only** (Contents: read/write, Issues: read, Pull requests: read/write, Metadata: read, on the single test repository) |
| `JWT_SECRET` | required, >= 32 random characters (generated by `setup.sh`) |
| `ALLOW_REGISTRATION` | the first account becomes admin; further sign-ups only if `true` |
| `WORKFLOW_ENGINE` | `native` (tested default) or `langgraph` |

## Testing
```bash
cd backend && source .venv/bin/activate
python -m unittest discover -s tests -t . -p "test_*.py"            # or: pytest
DEVPILOT_TEST_DATABASE_URL=postgresql://devpilot:devpilot@localhost:5432/devpilot_test \
  python -m unittest tests.test_metadata_store tests.test_rag_vector   # real PostgreSQL/pgvector (disposable *test* DB only!)
python -m unittest tests.test_sandbox_docker_integration            # real Docker isolation
python -m app.evaluation.cli validate --executor docker             # prove the 20 benchmark tasks are sound
cd ../frontend && npm run build && npm test
```

## Security features
Docker isolation (no network, non-root, limits, read-only rootfs, private workspace copy, no host fallback) - path traversal and symlink protection - protected files (`.github/`, `.env`, keys) - secret filtering before indexing and in review - prompt-injection defences (untrusted text fenced and never executed, closing-tag escape, backend-owned decisions) - least-privilege GitHub token held only by the backend - backend-enforced authorisation, rate limits and token expiry - **human approval before any push or PR** with a content-hash check - never pushes to default branches. Details and limits: [docs/security.md](docs/security.md).

## Evaluation methodology
20 small Python bug-fix tasks (10 categories x 2). A task counts as **resolved** only if the hidden acceptance tests pass, the original regression tests pass, no tamper/sandbox violation occurred **and the Reviewer approved**. The original visible tests are restored and hidden tests injected only at scoring time; hidden tests and reference patches are never in the agent workspace. Unmeasured metrics are `n/a`, never 0. See [docs/evaluation.md](docs/evaluation.md).

Real results in `benchmarks/results/` are **baselines**, not agent performance: `noop` (changes nothing) resolves 0/20 and `oracle` (applies the reference patch) passes 20/20 of the tests, proving the benchmark and harness are sound. **No DevPilot agent score exists yet**; produce one with `python -m app.evaluation.cli run --runner agent --executor docker` (needs Docker + Gemini key).

## Screenshots
_Placeholders: add your own screenshots after your first run._
`docs/screenshots/dashboard.png` - `repositories.png` - `indexing.png` - `rag-search.png` - `run-monitor.png` - `diff.png` - `tests.png` - `review.png` - `approval.png` - `benchmark.png`

## Known limitations
- Container isolation shares the host kernel (use gVisor/Kata/Firecracker for hostile multi-tenant use); disk use inside the workspace copy is not capped.
- The sandbox image is prebuilt and offline: repositories needing extra dependencies fail as *environment* failures. Python repositories (pytest/unittest) only.
- Native engine cannot resume a run interrupted by a server restart (it is marked failed). LangGraph with a checkpointer would add that, but is unverified here.
- The Gemini model names are defaults from memory and may change; set them in `.env`.
- LangSmith only traces the LangGraph engine; GitPython is not used.

## Future improvements
Resume interrupted runs (LangGraph + PostgreSQL checkpointer) - more languages in the sandbox - GitHub App authentication - reranking with a cross-encoder - larger benchmark (SWE-bench-style) - WebSocket updates - GitPython behind the existing git interface.
