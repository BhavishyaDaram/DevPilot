# DevPilot

DevPilot is an agentic AI software development assistant that automates issue-to-pull-request workflows while keeping humans in control of final publishing. Given a GitHub issue, it indexes the repository, plans a fix, modifies code on a feature branch, executes tests inside an isolated Docker sandbox, runs a bounded debug-retry loop, performs an independent code review, and waits for explicit user approval before pushing a branch or opening a pull request.

## Problem Statement

Resolving repository issues involves repetitive manual steps: locating relevant files across a codebase, diagnosing failing tests, verifying changes safely without risking host execution, and checking diffs against security and scope constraints before opening a pull request. DevPilot structures these steps into a deterministic, observable multi-agent pipeline with strict workspace isolation and a human-in-the-loop approval gate.

## Key Features

- **Multi-agent workflow**: Coordinates `PlannerAgent`, `CoderAgent`, `DebuggerAgent`, and `ReviewerAgent` through a shared `RunState`, supporting both a native step runner and a LangGraph workflow adapter.
- **Repository-aware RAG**: Chunks source files using Python's `ast` module (with optional Tree-sitter support for other languages), generates Gemini embeddings (`768` dimensions), stores vectors in PostgreSQL with `pgvector` (HNSW cosine index), supports incremental re-indexing per file hash, and verifies retrieved chunks against live workspace files before agents edit code.
- **Docker test sandbox**: Executes test suites (`pytest` and `unittest`) inside a network-disabled, read-only root filesystem container running as a non-root user (`UID 10001`) with CPU, memory, PID, file-size, and timeout limits against a private copy of the workspace.
- **Bounded debug loop**: Analyzes test failures deterministically first to separate code bugs from environment/dependency errors, then runs up to 3 debug-and-edit retries while halting early on no-op edits or timeouts.
- **Independent code review**: Combines deterministic backend checks (secrets, dangerous patterns, protected paths, unrelated file modifications, change size, test presence) with LLM review. The LLM cannot override failing backend checks.
- **Human approval gate**: Committing, pushing (`devpilot/*` branches only), and opening a GitHub PR only occur inside `Pipeline.approve()`, which re-verifies passing tests, review approval, and a matching workspace SHA-256 fingerprint.
- **Web dashboard**: React + TypeScript interface with live run progress streamed over Server-Sent Events (with polling fallback), repository management, RAG search, diff inspection, review findings, and benchmark reports.
- **Authentication & authorization**: `scrypt` password hashing, HS256 JWT tokens, admin/user roles, per-process rate limiting, and backend-enforced run ownership checks.
- **Evaluation harness**: 20 reproducible Python bug-fix tasks across 10 categories with hidden acceptance tests, tamper detection, and JSON/Markdown report generation.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, Lucide icons |
| Backend | Python 3.11+, FastAPI, Uvicorn, Pydantic / pydantic-settings |
| Orchestration | Native pipeline engine (`WORKFLOW_ENGINE=native`) and LangGraph (`WORKFLOW_ENGINE=langgraph`) |
| LLM & Embeddings | Google Gemini (`google-genai`), `768`-dimensional embeddings |
| Database & Vector Store | PostgreSQL 16 + `pgvector` (`psycopg` 3, plain SQL migrations) |
| Code Parsing | Python stdlib `ast` (optional `tree-sitter-language-pack`) |
| Execution Sandbox | Docker CLI (`devpilot-python-sandbox:3.11`) |
| Testing | Python `unittest` / `pytest`, Vitest |

## System Architecture

```text
React Frontend (Vite)
   │  HTTP / SSE (Bearer JWT)
   ▼
FastAPI API (app/api/routes.py, app/api/health.py)
   │
   ▼
AppService (app/services/app_service.py) ── Auth, Authorization, Rate Limiting
   │
   ├──► VectorService / PgVectorStore ◄──► PostgreSQL + pgvector (code_chunks)
   ├──► PostgresMetadataStore         ◄──► PostgreSQL (users, repos, runs, events, approvals, PRs)
   └──► Pipeline (app/orchestration/pipeline.py)
           ├── GitHubClient & Git tools
           ├── PlannerAgent ──► CoderAgent ──► Docker Sandbox (execute_in_sandbox)
           │                                         │ (on failure, max 3 retries)
           │                                         ▼
           │                                   DebuggerAgent
           └── ReviewerAgent ──► [Human Approval Gate] ──► Push branch & Open PR
```

## Multi-Agent Workflow

Each run progresses through discrete stages persisted in `RunState`:

1. **`acquire`**: Validates the repository and issue via GitHub REST API and clones the default branch into a per-run workspace.
2. **`analyze`**: Detects project language/test framework and runs incremental RAG indexing (`RepositoryIndexer`).
3. **`plan`**: `PlannerAgent` retrieves live-verified code context and outputs a structured `Plan` (summary, root cause hypothesis, relevant files, proposed changes, test strategy, acceptance criteria).
4. **`branch`**: Creates a local `devpilot/issue-<number>-<run_id>` branch.
5. **`code`**: `CoderAgent` reads current on-disk files and applies atomic edits (`edit`, `create`, `delete`).
6. **`validate`**: Runs tests in the Docker sandbox. On failure, `DebuggerAgent` classifies the failure (`analyze_failure`) and produces a diagnosis for `CoderAgent`, repeating up to 3 retries (`run_validation_loop`).
7. **`review`**: `ReviewerAgent` inspects the real git diff, test results, and static checks. If rejected, one rework round is allowed before stopping as `review_rejected`.
8. **`approval` / `publish`**: Run pauses at `awaiting_approval`. Approving triggers `Pipeline.approve()`, which re-verifies all checks and the workspace fingerprint before committing, pushing, and opening a GitHub PR.

### Agent Responsibilities

- **Planner (`app/agents/planner.py`)**: Read-only agent that inspects repository structure and RAG context to produce a validated `Plan`.
- **Coder (`app/agents/coder.py`)**: Applies minimal, atomic file edits against live workspace files through `app/tools/file_system.py`.
- **Debugger (`app/agents/debugger.py`)**: Separates environment/dependency failures from code failures and generates targeted fix instructions from test output and retrieved code.
- **Reviewer (`app/agents/reviewer.py`)**: Evaluates the actual git diff and test logs without seeing the Coder's claims, enforcing deterministic security and scope checks.

## Project Structure

```text
DevPilot/
├── backend/
│   ├── app/
│   │   ├── agents/          # Planner, Coder, Debugger, Reviewer, schemas, JSON parser
│   │   ├── api/             # FastAPI routes and health checks
│   │   ├── core/            # Settings, logging redaction, scrypt/JWT security
│   │   ├── database/        # MetadataStore protocol, PostgreSQL store, SQLite test double, migrations
│   │   ├── evaluation/      # Benchmark loader, runners, harness, metrics, CLI, reports
│   │   ├── orchestration/   # Pipeline, validation loop, routing, LangGraph graph builder
│   │   ├── rag/             # Scanning, AST/Tree-sitter chunking, Gemini embeddings, pgvector store, verifier
│   │   ├── sandbox/         # Sandbox policy, Docker CLI manager, isolated execution
│   │   ├── services/        # AppService business logic and LLM provider abstraction
│   │   ├── tools/           # Workspace path guards, filesystem edits, git, GitHub, test runner
│   │   └── main.py          # FastAPI app factory
│   ├── migrations/          # Forward-only SQL migrations (0001_init, 0002_pgvector, 0003_users)
│   ├── tests/               # Unit and integration tests
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements-optional.txt
├── frontend/
│   ├── dev-tools/           # Dependency-free mock backend for UI development
│   └── src/
│       ├── components/      # UI primitives, charts, run visualizers, navigation shell
│       ├── lib/             # Agent state derivation, diff parser, SSE parser, syntax highlighter, stats
│       └── pages/           # Dashboard, Repositories, Indexing, Search, NewTask, Runs, Run tabs, PRs, Evaluation, Settings, Login
├── benchmarks/
│   ├── authoring/           # Benchmark source definitions and generator
│   ├── bug_cases/           # 20 issue specifications
│   ├── sample_repos/        # Buggy repositories visible to agents
│   ├── hidden_tests/        # Private acceptance tests and reference patches
│   └── results/             # Saved evaluation reports
├── docs/                    # API, architecture, evaluation, and security notes
├── infra/                   # Docker Compose for PostgreSQL+pgvector and sandbox Dockerfile
├── scripts/                 # Setup, DB startup, sandbox build, and dev launch scripts
├── .env.example
└── README.md
```

## Installation

Prerequisites:
- Python 3.11+
- Node.js 20+
- Docker Desktop (or Docker Engine with Compose)

Run the setup script from the repository root:

```bash
./scripts/setup.sh
```

This creates `backend/.venv`, installs Python dependencies from `backend/requirements.txt`, creates `.env` from `.env.example` with a generated `JWT_SECRET`, and installs frontend dependencies.

## Environment Configuration

Edit `.env` at the project root before starting the backend:

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection URL (default matches `infra/docker-compose.yml` on port `5433` or local `5432`) |
| `GEMINI_API_KEY` | Google Gemini API key |
| `GEMINI_MODEL` | Chat model name (default: `gemini-2.5-flash`) |
| `EMBEDDING_MODEL` | Embedding model name (default: `gemini-embedding-001`) |
| `EMBEDDING_DIMENSION` | Embedding vector size (must remain `768` to match `migrations/0002_pgvector.sql`) |
| `GITHUB_TOKEN` | Fine-grained GitHub token used only by the backend (`Contents`, `Issues`, `Pull requests`, `Metadata`) |
| `JWT_SECRET` | Random secret with at least 32 characters |
| `ALLOW_REGISTRATION` | The first registered user becomes `admin`; subsequent registrations require `true` |
| `WORKFLOW_ENGINE` | `native` (default) or `langgraph` |
| `CORS_ORIGINS` | Allowed frontend origins (default: `http://localhost:5173`) |
| `LANGSMITH_TRACING` | Optional LangSmith tracing (`true`/`false`) |

## Local Execution

1. Build the sandbox Docker image and start PostgreSQL + pgvector:

```bash
./scripts/build_sandbox.sh
./scripts/db_up.sh
```

`./scripts/db_up.sh` starts the `pgvector/pgvector:pg16` container via `infra/docker-compose.yml` and runs `python -m app.database.migrate`.

2. Start the FastAPI backend (port `8000`):

```bash
./scripts/start_backend.sh
```

3. Start the React frontend (port `5173`) in a separate terminal:

```bash
./scripts/start_frontend.sh
```

To run the frontend against the built-in mock backend instead of a live server:

```bash
cd frontend
node dev-tools/mock-backend.mjs
npm run dev
```

## Docker Support

- **Database & Sandbox (`infra/docker-compose.yml`)**: Starts `pgvector/pgvector:pg16` bound to `127.0.0.1:5433` and defines the `sandbox` image build profile (`devpilot-python-sandbox:3.11`).
- **Backend Container (`backend/Dockerfile`)**: Packages the FastAPI application (`uvicorn app.main:app_factory --factory --host 0.0.0.0 --port 8000`). For local execution of the Docker test sandbox, run the backend on the host rather than mounting the host Docker socket into a container.

## Testing

Backend unit and integration suite:

```bash
cd backend
source .venv/bin/activate
python -m unittest discover -s tests -t . -p "test_*.py"
```

Real PostgreSQL + pgvector contract tests (use a disposable test database whose name contains `test`):

```bash
DEVPILOT_TEST_DATABASE_URL=postgresql://devpilot:devpilot@localhost:5433/devpilot_test \
  python -m unittest tests.test_metadata_store tests.test_rag_vector
```

Real Docker sandbox isolation tests (requires Docker running and `devpilot-python-sandbox:3.11` built):

```bash
python -m unittest tests.test_sandbox_docker_integration
```

Frontend tests and production build:

```bash
cd frontend
npm test
npm run build
```

## Evaluation

Validate all 20 benchmark tasks inside Docker:

```bash
cd backend
python -m app.evaluation.cli validate --executor docker
```

Run baselines or the full agent pipeline (writes JSON and Markdown reports to `benchmarks/results/`):

```bash
python -m app.evaluation.cli run --runner noop --executor docker
python -m app.evaluation.cli run --runner oracle --executor docker
python -m app.evaluation.cli run --runner agent --executor docker
```

The `--runner agent` mode requires `GEMINI_API_KEY` and Docker, and refuses `--executor host-trusted` so generated code never executes on the host.

## API Documentation

Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs` when the backend is running.

- **Health**: `GET /health`, `GET /health/db`, `GET /health/vector`, `GET /health/llm`
- **Auth**: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- **Repositories & RAG**: `GET/POST /api/repositories`, `GET/DELETE /api/repositories/{repo_id}`, `GET /api/repositories/{repo_id}/issues`, `POST /api/repositories/{repo_id}/index`, `GET /api/repositories/{repo_id}/search`
- **Runs & Approval**: `POST /api/runs`, `POST /api/runs/{run_id}/resume`, `GET /api/runs`, `GET /api/runs/{run_id}`, `GET /api/runs/{run_id}/events`, `GET /api/runs/{run_id}/stream` (SSE), `POST /api/runs/{run_id}/approve`, `POST /api/runs/{run_id}/reject`, `GET /api/pull-requests`
- **Evaluation & Settings**: `GET /api/evaluation/reports`, `GET /api/evaluation/reports/{name}`, `GET /api/settings`

Additional reference notes are in [docs/architecture.md](docs/architecture.md), [docs/api.md](docs/api.md), [docs/evaluation.md](docs/evaluation.md), and [docs/security.md](docs/security.md).
