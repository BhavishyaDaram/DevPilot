# Sandbox security model

Threat model: repositories, issue text, test code and test output are all untrusted.

| Control | Mechanism | Verified by |
|---|---|---|
| No host execution | Test argv is built by `tools/test_runner.py` from a detected framework; only `docker` is ever spawned. Docker unavailable => `sandbox_error`, never a host fallback. | `test_no_host_execution_and_no_fallback_when_docker_missing` (patches `subprocess`), real-Docker probes |
| No network | `--network none`, `--pull=never` | argv unit tests; real probe `test_no_network` (not run here) |
| Non-root | `--user 10001:10001`, `--cap-drop ALL`, `no-new-privileges` | argv tests; real probe `test_non_root` (not run here) |
| Resource limits | `--cpus`, `--memory` = `--memory-swap`, `--pids-limit`, `ulimit fsize/nofile`, bounded output capture, wall-clock timeout + forced `docker rm -f` | argv tests, runner tests (real subprocess), real timeout/OOM probes (not run here) |
| Controlled mount | Only a private COPY of the workspace (no `.git`, no `node_modules`) is mounted at `/workspace`; the real workspace is never mounted, so tests cannot tamper with it; symlinks are copied as links and never chmod-ed | `test_container_mounts_private_copy...`, `test_symlink_to_host_file...` |
| No secrets | Fixed env allowlist (`HOME`, `PYTHONDONTWRITEBYTECODE`, `PYTHONUNBUFFERED`); no token is passed; no docker socket | `test_single_mount_and_fixed_env`, `test_dangerous_options_absent` |
| Immutable image/rootfs | `--read-only` + 64 MB `/tmp` tmpfs; image must be in an allowlist | policy tests |
| Honest results | `passed` needs exit 0 AND a confirmed passing test; exit 5 / "0 tests" => `no_tests`; exit 0 without a count => `unverified` | classification tests |

## Known limitations (honest)
- Shared host kernel: this is container isolation, not a VM. A kernel/runtime escape is out of scope; for hostile multi-tenant use add gVisor/Kata/Firecracker.
- The scratch copy lives on host disk; `fsize` limits single files but total disk usage of the writable `/workspace` is not capped.
- Prebuilt image only: repository-specific dependencies are NOT installed (network is off), so such repos fail as `environment` failures and the loop stops instead of retrying.
- Python (pytest/unittest) only. The docker CLI is used instead of the Docker SDK.
- A repository can print text that mimics an environment error to stop its own run; this only causes a stop, never an escalation.
- The real-Docker tests exist but must be run on a machine with Docker; see `tests/test_sandbox_docker_integration.py`.

## Application-level security (added with the agents, API and RAG)
| Control | Mechanism | Verified by |
|---|---|---|
| Human approval | `Pipeline.approve()` is the only path that commits/pushes/opens a PR; it re-checks tests passed, review approved and `workspace_fingerprint == reviewed hash` | `tests/test_agents_pipeline.py`, `test_graph_api_wiring.py` |
| No push to default branch | branch names must match `devpilot/<slug>`; `main`/`master`/etc. refused by `git_tools` and `create_pull_request` | `test_tools_edit_git.py` |
| Prompt injection | issue/repo/log text is fenced in tags, closing tags defused, system prompts declare it untrusted; decisions (approval, environment failure, review verdict floor) are made by backend code | `test_agents_pipeline.py::SecurityTests` |
| Edit safety | exact-once `edit_file`, atomic multi-edit with rollback, protected paths (`.github/`, `.env`, keys), size/binary limits, path/symlink checks | `test_tools_edit_git.py` |
| Review independence | Reviewer never receives the Coder's summary; backend checks cannot be overridden by the LLM | `test_agents_pipeline.py::ReviewTests` |
| Secrets in RAG | secret files skipped, secret-bearing chunks dropped before embedding | `test_rag_ingest.py` |
| Repository isolation | per-repository `repository_id` scoping in every SQL statement + result re-check | `test_pg_sql.py`, `test_rag_vector.py`, `test_rag_retrieval.py` |
| AuthN/Z | scrypt, HS256 with algorithm pinning, expiry, roles, owner-or-admin checks, login and run rate limits, weak `JWT_SECRET` refused at startup | `test_security_service.py` |
| Token hygiene | GitHub token only in backend env; passed to git through environment config (never argv or `.git/config`); scrubbed from errors, events and logs | `test_agents_pipeline.py`, `test_graph_api_wiring.py` |

Known gaps: the SSE endpoint accepts a token in the query string (access logs may record it; use a short-lived token or a reverse proxy that strips it); browser `sessionStorage` token storage is exposed to XSS (React escapes content; no `dangerouslySetInnerHTML` is used); rate limits are per process.
