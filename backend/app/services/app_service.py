"""Application service implementing business logic, authorization, and rate limits."""
from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path

from app.core.security import AuthError, RateLimiter, create_token, hash_password, validate_secret, verify_password, verify_token
from app.database.base import StoreError
from app.orchestration.pipeline import ApprovalError, Pipeline
from app.rag.indexer import RepositoryIndexer
from app.rag.retriever import Retriever
from app.tools.base import ToolError, logger
from app.tools.github_tools import fetch_repository_metadata, list_repository_issues, validate_repository_and_issue
from app.tools.repository import clone_repository

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,40}$")
REPORT_RE = re.compile(r"^[A-Za-z0-9_.\-]+\.(json|md)$")
HIDDEN_STATE_KEYS = {"workspace"}


class ServiceError(Exception):
    status = 400


class BadRequest(ServiceError):
    status = 400


class Unauthorized(ServiceError):
    status = 401


class Forbidden(ServiceError):
    status = 403


class NotFound(ServiceError):
    status = 404


class Conflict(ServiceError):
    status = 409


class RateLimited(ServiceError):
    status = 429


class AppService:
    def __init__(
        self,
        *,
        store,
        pipeline: Pipeline,
        vectors,
        github,
        jwt_secret: str,
        workspace_root: str,
        allow_registration: bool = False,
        clone=None,
        executor=None,
        reports_dir: str | Path | None = None,
        info: dict | None = None,
        docker_check=None,
        login_limiter: RateLimiter | None = None,
        run_limiter: RateLimiter | None = None,
    ):
        validate_secret(jwt_secret)
        self.store = store
        self.pipeline = pipeline
        self.vectors = vectors
        self.github = github
        self.secret = jwt_secret
        self.workspace_root = workspace_root
        self.allow_registration = allow_registration
        self.clone = clone or (lambda url, root, run_id, token: clone_repository(url, root, run_id, token=token or None))
        self.executor = executor
        self.reports_dir = Path(reports_dir) if reports_dir else None
        self.info = info or {}
        self.docker_check = docker_check
        self.login_limiter = login_limiter or RateLimiter(8, 300)
        self.run_limiter = run_limiter or RateLimiter(10, 3600)

    def _submit(self, fn, *args) -> None:
        def safe():
            try:
                fn(*args)
            except Exception as exc:
                logger.error("background task failed: %s", type(exc).__name__)

        if self.executor is None:
            safe()
        else:
            self.executor.submit(safe)

    def register(self, username: str, password: str) -> dict:
        if not USERNAME_RE.match(username or ""):
            raise BadRequest("username must be 3-40 characters: letters, digits, . _ -")
        is_first_user = self.store.count_users() == 0
        if not is_first_user and not self.allow_registration:
            raise Forbidden("registration is closed")
        try:
            hashed = hash_password(password or "")
        except AuthError as exc:
            raise BadRequest(str(exc))
        role = "admin" if is_first_user else "user"
        try:
            self.store.create_user(username, hashed, role)
        except StoreError as exc:
            raise Conflict(str(exc))
        return {"username": username, "role": role}

    def login(self, username: str, password: str) -> dict:
        if not self.login_limiter.allow(f"login:{username}"):
            raise RateLimited("too many login attempts; wait a few minutes")
        user = self.store.get_user(username or "")
        # Hash a dummy string when the user does not exist to keep response timing uniform.
        password_hash = user["password_hash"] if user else hash_password("x" * 12)
        if not user or not verify_password(password or "", password_hash):
            raise Unauthorized("invalid username or password")
        token = create_token(self.secret, user["username"], user["role"])
        return {
            "access_token": token,
            "token_type": "bearer",
            "username": user["username"],
            "role": user["role"],
        }

    def authenticate(self, token: str) -> dict:
        try:
            claims = verify_token(self.secret, token)
        except AuthError as exc:
            raise Unauthorized(str(exc))
        return {"username": claims["sub"], "role": claims["role"]}

    def add_repository(self, user: dict, owner: str, name: str) -> dict:
        try:
            meta = fetch_repository_metadata(self.github, owner, name)
        except ToolError as exc:
            raise (NotFound if exc.code == "not_found" else BadRequest)(f"GitHub: {exc.message}")
        try:
            repo_id = self.store.add_repository(owner, name, meta.default_branch)
        except StoreError as exc:
            raise Conflict(str(exc))
        return self.get_repository(repo_id)

    def get_repository(self, repo_id: int) -> dict:
        repo = self.store.get_repository(repo_id)
        if repo is None:
            raise NotFound(f"repository {repo_id} not found")
        return {**repo, "index": self.store.get_index_status(repo_id)}

    def list_repositories(self, user: dict) -> list:
        return [self.get_repository(repo["id"]) for repo in self.store.list_repositories()]

    def delete_repository(self, user: dict, repo_id: int) -> None:
        if user["role"] != "admin":
            raise Forbidden("only an admin can remove a repository")
        self.get_repository(repo_id)
        self.vectors.drop_repository(repo_id)
        self.store.delete_repository(repo_id)

    def index_repository(self, repo_id: int, reset: bool = False) -> dict:
        repo = self.get_repository(repo_id)
        run_id = f"index-{repo_id}-{uuid.uuid4().hex[:6]}"
        self.store.set_index_status(repo_id, repo["default_branch"], "indexing")
        try:
            if reset:
                RepositoryIndexer(self.vectors, self.store).reset(repo_id)
            info = self.clone(
                f"https://github.com/{repo['owner']}/{repo['name']}",
                self.workspace_root,
                run_id,
                getattr(self.pipeline, "token", ""),
            )
            try:
                report = RepositoryIndexer(self.vectors, self.store).index(
                    repo_id,
                    f"{repo['owner']}/{repo['name']}",
                    repo["default_branch"],
                    info["path"],
                    info["head_commit"],
                )
            finally:
                shutil.rmtree(Path(self.workspace_root) / run_id, ignore_errors=True)
            return report.to_dict()
        except Exception as exc:
            self.store.set_index_status(repo_id, repo["default_branch"], "failed", error=f"{type(exc).__name__}: {exc}")
            raise

    def start_index(self, user: dict, repo_id: int, reset: bool = False) -> dict:
        repo = self.get_repository(repo_id)
        if (repo["index"] or {}).get("status") == "indexing":
            raise Conflict("this repository is already being indexed")
        self.store.set_index_status(repo_id, repo["default_branch"], "indexing")
        self._submit(self.index_repository, repo_id, reset)
        return self.get_repository(repo_id)

    def search(
        self,
        user: dict,
        repo_id: int,
        query: str,
        *,
        top_k: int = 8,
        language: str | None = None,
        chunk_type: str | None = None,
        path_prefix: str | None = None,
    ) -> list:
        repo = self.get_repository(repo_id)
        if not (query or "").strip() or len(query) > 500:
            raise BadRequest("query must be 1-500 characters")
        if not 1 <= top_k <= 25:
            raise BadRequest("top_k must be between 1 and 25")
        if (repo["index"] or {}).get("status") not in ("ready", "partial"):
            raise Conflict("this repository has not been indexed yet")
        hits = Retriever(self.vectors).search(
            repo_id,
            query,
            top_k=top_k,
            branch=repo["default_branch"],
            language=language,
            chunk_type=chunk_type,
            path_prefix=path_prefix,
        )
        return [
            {
                "citation": hit.citation,
                "file_path": hit.file_path,
                "start_line": hit.start_line,
                "end_line": hit.end_line,
                "score": hit.score,
                "language": hit.metadata.get("programming_language"),
                "chunk_type": hit.metadata.get("chunk_type"),
                "function_name": hit.metadata.get("function_name"),
                "class_name": hit.metadata.get("class_name"),
                "text_as_indexed": hit.text,
            }
            for hit in hits
        ]

    def _can_see(self, user: dict, state: dict) -> bool:
        return user["role"] == "admin" or state.get("requested_by") == user["username"]

    def _run_view(self, run: dict) -> dict:
        state = {k: v for k, v in run["state"].items() if k not in HIDDEN_STATE_KEYS}
        return {
            "id": run["id"],
            "status": run["status"],
            "phase": run["phase"],
            "issue_number": run["issue_number"],
            "repository_id": run["repository_id"],
            "created_at": run["created_at"],
            "updated_at": run["updated_at"],
            "finished_at": run["finished_at"],
            "state": state,
        }

    def _get_authorised(self, user: dict, run_id: str) -> dict:
        run = self.store.get_run(run_id)
        if run is None:
            raise NotFound(f"run {run_id} not found")
        if not self._can_see(user, run["state"]):
            raise Forbidden("you do not have access to this run")
        return run

    def _map_github_error(self, exc: ToolError) -> ServiceError:
        if exc.code in ("not_found", "repo_not_found", "issue_not_found"):
            return NotFound(f"GitHub: {exc.message}")
        if exc.code == "unauthorized":
            return Unauthorized(f"GitHub: {exc.message}")
        if exc.code == "forbidden":
            return Forbidden(f"GitHub: {exc.message}")
        if exc.code == "rate_limited":
            return RateLimited(f"GitHub: {exc.message}")
        return BadRequest(f"GitHub: {exc.message}")

    def list_issues(self, user: dict, repo_id: int, state: str = "open") -> list:
        repo = self.get_repository(repo_id)
        try:
            return list_repository_issues(self.github, repo["owner"], repo["name"], state=state)
        except ToolError as exc:
            raise self._map_github_error(exc)

    def start_run(self, user: dict, repository_id: int, issue_number: int) -> dict:
        if not isinstance(issue_number, int) or isinstance(issue_number, bool) or issue_number < 1:
            raise BadRequest("issue_number must be a positive integer")
        repo = self.get_repository(repository_id)
        try:
            validate_repository_and_issue(self.github, repo["owner"], repo["name"], issue_number)
        except ToolError as exc:
            raise self._map_github_error(exc)
        if not self.run_limiter.allow(f"run:{user['username']}"):
            raise RateLimited("too many runs started recently; try again later")
        run_id = self.pipeline.create_run(repository_id, issue_number, user["username"])
        self._submit(self.pipeline.execute, run_id)
        return self._run_view(self.store.get_run(run_id))

    def resume_run(self, user: dict, run_id: str) -> dict:
        self._get_authorised(user, run_id)
        try:
            start_step = self.pipeline.prepare_resume(run_id)
        except ApprovalError as exc:
            raise Conflict(str(exc))
        self._submit(self.pipeline.resume_from, run_id, start_step)
        return self.get_run(user, run_id)

    def get_run(self, user: dict, run_id: str) -> dict:
        return self._run_view(self._get_authorised(user, run_id))

    def list_runs(self, user: dict, limit: int = 50) -> list:
        out = []
        for row in self.store.list_runs(limit):
            run = self.store.get_run(row["id"])
            if run and self._can_see(user, run["state"]):
                st = run["state"]
                out.append({
                    **row,
                    "owner": st.get("owner"),
                    "repo": st.get("repo"),
                    "title": (st.get("issue") or {}).get("title", ""),
                    "requested_by": st.get("requested_by"),
                    "retries_used": st.get("retries_used", 0),
                    "duration_seconds": st.get("duration_seconds"),
                    "tokens": st.get("tokens") or {"input": 0, "output": 0, "complete": True},
                    "error": st.get("error", ""),
                    "workflow_engine": st.get("workflow_engine", "native"),
                })
        return out

    def events(self, user: dict, run_id: str, after: int = 0, limit: int = 200) -> list:
        self._get_authorised(user, run_id)
        return self.store.events_after(run_id, after, limit)

    def approve(self, user: dict, run_id: str) -> dict:
        self._get_authorised(user, run_id)
        try:
            self.pipeline.approve(run_id, user["username"])
        except ApprovalError as exc:
            raise Conflict(str(exc))
        return self.get_run(user, run_id)

    def reject(self, user: dict, run_id: str, reason: str = "") -> dict:
        self._get_authorised(user, run_id)
        try:
            self.pipeline.reject(run_id, user["username"], reason[:500])
        except ApprovalError as exc:
            raise Conflict(str(exc))
        return self.get_run(user, run_id)

    def list_pull_requests(self, user: dict) -> list:
        out = []
        for pr in self.store.list_pull_requests():
            run = self.store.get_run(pr["run_id"])
            if run and self._can_see(user, run["state"]):
                st = run["state"]
                out.append({
                    **pr,
                    "repo": f"{st.get('owner')}/{st.get('repo')}",
                    "issue_number": st.get("issue_number"),
                    "title": (st.get("issue") or {}).get("title", ""),
                })
        return out

    def recover_orphans(self) -> int:
        """Mark in-flight runs from an earlier process as failed on startup."""
        recovered = 0
        for row in self.store.list_runs(1000):
            if row["status"] in ("queued", "running"):
                run = self.store.get_run(row["id"])
                run["state"].update(status="failed", error="interrupted by a server restart; start a new run")
                self.store.save_state(row["id"], run["state"])
                self.store.add_event(row["id"], "run_failed", {"error": "interrupted by a server restart"})
                recovered += 1
        return recovered

    def list_reports(self, user: dict) -> list:
        if not self.reports_dir or not self.reports_dir.is_dir():
            return []
        out = []
        for report_file in sorted(self.reports_dir.glob("*.json"), reverse=True):
            try:
                data = json.loads(report_file.read_text())
                md_file = report_file.with_suffix(".md")
                out.append({
                    "name": report_file.name,
                    "markdown": md_file.name if md_file.exists() else None,
                    "generated_at_utc": data["generated_at_utc"],
                    "runner": data["runner"],
                    "executor": data["executor"]["name"],
                    "n_tasks": data["aggregate"]["n_tasks"],
                    "aggregate": data["aggregate"],
                })
            except (OSError, KeyError, json.JSONDecodeError):
                continue
        return out

    def get_report(self, user: dict, name: str) -> dict:
        if not REPORT_RE.match(name or "") or not self.reports_dir:
            raise BadRequest("invalid report name")
        report_path = (self.reports_dir / name).resolve()
        if self.reports_dir.resolve() not in report_path.parents or not report_path.is_file():
            raise NotFound("report not found")
        return json.loads(report_path.read_text()) if name.endswith(".json") else {"markdown": report_path.read_text()}

    def settings_view(self, user: dict) -> dict:
        docker = {"available": False, "detail": "not checked"}
        if self.docker_check:
            try:
                self.docker_check()
                docker = {"available": True, "detail": "Docker daemon reachable"}
            except Exception as exc:
                docker = {"available": False, "detail": str(exc)[:200]}
        return {**self.info, "docker": docker, "registration_open": self.allow_registration}
