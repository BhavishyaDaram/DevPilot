# HTTP API (FastAPI, prefix `/api`)
All routes except register, login and `/health*` require `Authorization: Bearer <token>`. Authorisation (owner/admin) is enforced in `AppService`, never by the frontend.

| Method | Path | Purpose |
|---|---|---|
| POST | /auth/register | create an account (first user = admin; later only if `ALLOW_REGISTRATION=true`) |
| POST | /auth/login | returns a bearer token (rate limited) |
| GET | /auth/me | current user |
| GET/POST | /repositories | list / connect a repository (validated against GitHub) |
| GET/DELETE | /repositories/{id} | details with index status / remove (admin) |
| POST | /repositories/{id}/index | start (incremental) indexing, 202 |
| GET | /repositories/{id}/search?q=&top_k=&language=&chunk_type=&path_prefix= | RAG search, one repository only |
| POST | /runs | start an agent run `{repository_id, issue_number}`, 202 |
| GET | /runs, /runs/{id} | list / full run state (plan, tests, diff, review) |
| GET | /runs/{id}/events?after= | execution history |
| GET | /runs/{id}/stream | Server-Sent Events (also accepts `?token=` because EventSource cannot set headers) |
| POST | /runs/{id}/approve | **human approval**: pushes `devpilot/*` branch, opens the PR |
| POST | /runs/{id}/reject | reject, publishes nothing |
| GET | /pull-requests | PRs opened by approved runs |
| GET | /evaluation/reports, /evaluation/reports/{name} | benchmark reports |
| GET | /settings | non-secret configuration and Docker availability |
| GET | /health, /health/db, /health/vector, /health/llm | liveness and dependency checks |

Errors: `{"detail": "..."}` with 400/401/403/404/409/429; unexpected errors return a generic 500 without internals.
