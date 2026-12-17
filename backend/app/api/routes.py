"""HTTP API. Thin wrappers over AppService; every route except register/login/health requires a valid token,
and object-level authorisation is enforced inside the service (never by the frontend)."""
from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.services.app_service import AppService, Unauthorized

router = APIRouter(prefix="/api")


def get_service(request: Request) -> AppService:
    return request.app.state.service


def current_user(authorization: str | None = Header(default=None), svc: AppService = Depends(get_service)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Unauthorized("missing bearer token")
    return svc.authenticate(authorization[7:].strip())


def stream_user(authorization: str | None = Header(default=None), token: str | None = Query(default=None),
                svc: AppService = Depends(get_service)) -> dict:
    """EventSource cannot send headers, so the SSE endpoint alone also accepts ?token=."""
    raw = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else token
    if not raw:
        raise Unauthorized("missing token")
    return svc.authenticate(raw)


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=8, max_length=200)


class RepoIn(BaseModel):
    owner: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=120)


class RunIn(BaseModel):
    repository_id: int = Field(ge=1)
    issue_number: int = Field(ge=1)


class RejectIn(BaseModel):
    reason: str = Field(default="", max_length=500)


# ---- auth
@router.post("/auth/register")
def register(body: Credentials, svc: AppService = Depends(get_service)):
    return svc.register(body.username, body.password)


@router.post("/auth/login")
def login(body: Credentials, svc: AppService = Depends(get_service)):
    return svc.login(body.username, body.password)


@router.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return user


# ---- repositories and RAG
@router.get("/repositories")
def list_repositories(user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.list_repositories(user)


@router.post("/repositories", status_code=201)
def add_repository(body: RepoIn, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.add_repository(user, body.owner, body.name)


@router.delete("/repositories/{repo_id}", status_code=204)
def delete_repository(repo_id: int, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    svc.delete_repository(user, repo_id)


@router.get("/repositories/{repo_id}")
def get_repository(repo_id: int, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.get_repository(repo_id)


@router.get("/repositories/{repo_id}/issues")
def list_issues(repo_id: int, state: str = Query(default="open"), user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.list_issues(user, repo_id, state=state)


@router.post("/repositories/{repo_id}/index", status_code=202)
def index_repository(repo_id: int, reset: bool = False, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.start_index(user, repo_id, reset)


@router.get("/repositories/{repo_id}/search")
def search_repository(repo_id: int, q: str = Query(min_length=1, max_length=500), top_k: int = Query(default=8, ge=1, le=25),
                      language: str | None = None, chunk_type: str | None = None, path_prefix: str | None = None,
                      user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.search(user, repo_id, q, top_k=top_k, language=language, chunk_type=chunk_type, path_prefix=path_prefix)


# ---- runs
@router.post("/runs", status_code=202)
def start_run(body: RunIn, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.start_run(user, body.repository_id, body.issue_number)


@router.post("/runs/{run_id}/resume", status_code=202)
def resume_run(run_id: str, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.resume_run(user, run_id)


@router.get("/runs")
def list_runs(user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.list_runs(user)


@router.get("/runs/{run_id}")
def get_run(run_id: str, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.get_run(user, run_id)


@router.get("/runs/{run_id}/events")
def run_events(run_id: str, after: int = Query(default=0, ge=0), user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.events(user, run_id, after)


@router.get("/runs/{run_id}/stream")
def run_stream(run_id: str, after: int = Query(default=0, ge=0), user: dict = Depends(stream_user), svc: AppService = Depends(get_service)):
    svc.get_run(user, run_id)                                  # authorise BEFORE streaming starts

    def gen():
        last = after
        while True:
            events = svc.events(user, run_id, last, 200)
            for e in events:
                last = e["id"]
                yield f"id: {e['id']}\ndata: {json.dumps(e)}\n\n"
            if not events and svc.get_run(user, run_id)["status"] not in ("queued", "running"):
                yield "event: end\ndata: {}\n\n"
                return
            if not events:
                yield ": keep-alive\n\n"
            time.sleep(0.7)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/runs/{run_id}/approve")
def approve_run(run_id: str, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.approve(user, run_id)


@router.post("/runs/{run_id}/reject")
def reject_run(run_id: str, body: RejectIn, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.reject(user, run_id, body.reason)


@router.get("/pull-requests")
def pull_requests(user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.list_pull_requests(user)


# ---- evaluation and settings
@router.get("/evaluation/reports")
def list_reports(user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.list_reports(user)


@router.get("/evaluation/reports/{name}")
def get_report(name: str, user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.get_report(user, name)


@router.get("/settings")
def settings(user: dict = Depends(current_user), svc: AppService = Depends(get_service)):
    return svc.settings_view(user)
