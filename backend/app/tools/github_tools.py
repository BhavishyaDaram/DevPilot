"""GitHub read tools: fetch_issue and fetch_repository_metadata.

Uses only the stdlib; the HTTP transport is injectable for tests. Issue text is
untrusted input and is returned as data. The token is only ever placed in the
Authorization header and never logged or included in error messages.
"""
from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Callable

from app.tools.base import ToolError, logger

OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
MAX_BODY_CHARS = 20_000

Transport = Callable[..., tuple[int, dict, bytes]]  # (method, url, headers, timeout[, body])


def _urllib_transport(method: str, url: str, headers: dict, timeout: float, body: bytes | None = None):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


@dataclass(frozen=True)
class IssueInfo:
    owner: str
    repo: str
    number: int
    title: str
    body: str
    body_truncated: bool
    state: str
    author: str
    labels: list[str] = field(default_factory=list)
    comments: int = 0
    html_url: str = ""
    created_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class RepoMetadata:
    full_name: str
    default_branch: str
    clone_url: str
    html_url: str
    private: bool
    archived: bool
    language: str | None
    description: str
    has_issues: bool = True
    permissions: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


class GitHubClient:
    def __init__(self, token: str | None = None, *, base_url: str = "https://api.github.com",
                 transport: Transport | None = None, timeout: float = 15.0):
        self._token = token
        self._base = base_url.rstrip("/")
        self._transport = transport or _urllib_transport
        self._timeout = timeout

    def get_json(self, path: str) -> dict:
        data = self._request("GET", path)
        if not isinstance(data, dict):
            raise ToolError("bad_response", "unexpected GitHub response shape")
        return data

    def get_json_list(self, path: str) -> list:
        data = self._request("GET", path)
        if not isinstance(data, list):
            raise ToolError("bad_response", "expected a JSON list from GitHub")
        return data

    def post_json(self, path: str, body: dict) -> dict:
        data = self._request("POST", path, body)
        if not isinstance(data, dict):
            raise ToolError("bad_response", "unexpected GitHub response shape")
        return data

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "DevPilot",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            if body is None:
                status, resp_headers, raw = self._transport(method, self._base + path, headers, self._timeout)
            else:
                headers["Content-Type"] = "application/json"
                status, resp_headers, raw = self._transport(method, self._base + path, headers, self._timeout, json.dumps(body).encode())
        except (TimeoutError, socket.timeout) as exc:
            raise ToolError("timeout", f"GitHub request timed out: {type(exc).__name__}")
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)) or "timed out" in str(exc.reason).lower():
                raise ToolError("timeout", "GitHub request timed out")
            raise ToolError("network_error", f"GitHub request failed: {type(exc).__name__}")
        except Exception as exc:
            if "timeout" in str(exc).lower():
                raise ToolError("timeout", f"GitHub request timed out: {type(exc).__name__}")
            raise ToolError("network_error", f"GitHub request failed: {type(exc).__name__}")

        api_msg = self._safe_error_message(raw)
        if status == 404:
            raise ToolError("not_found", f"resource not found (or no access){f': {api_msg}' if api_msg and api_msg != 'Not Found' else ''}")
        if status == 401:
            raise ToolError("unauthorized", f"GitHub rejected the credentials (invalid or expired token){f': {api_msg}' if api_msg else ''}")
        if status in (403, 429):
            low = {k.lower(): v for k, v in resp_headers.items()}
            if low.get("x-ratelimit-remaining") == "0" or status == 429 or "rate limit" in api_msg.lower():
                raise ToolError("rate_limited", "GitHub rate limit exceeded")
            raise ToolError("forbidden", f"insufficient permissions for this resource{f': {api_msg}' if api_msg else ''}")
        if status >= 400:
            raise ToolError("github_error", f"unexpected GitHub status {status}{f': {api_msg}' if api_msg else ''}")
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ToolError("bad_response", "GitHub returned invalid JSON")
        if not isinstance(data, (dict, list)):
            raise ToolError("bad_response", "unexpected GitHub response shape")
        return data

    def _safe_error_message(self, raw: bytes) -> str:
        try:
            parsed = json.loads(raw)
            msg = str(parsed.get("message") or "") if isinstance(parsed, dict) else ""
        except Exception:
            msg = ""
        if self._token:
            msg = msg.replace(self._token, "***")
        return re.sub(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}", "***", msg)[:200]


def _validate(owner: str, repo: str) -> None:
    if not OWNER_RE.match(owner or "") or not REPO_RE.match(repo or "") or repo in (".", ".."):
        raise ToolError("invalid_repo", "invalid owner or repository name")


def fetch_issue(client: GitHubClient, owner: str, repo: str, number: int) -> IssueInfo:
    _validate(owner, repo)
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise ToolError("invalid_issue", "issue number must be a positive integer")
    logger.info("fetch_issue %s/%s#%d", owner, repo, number)
    d = client.get_json(f"/repos/{owner}/{repo}/issues/{number}")
    if "pull_request" in d:
        raise ToolError("not_an_issue", f"#{number} is a pull request, not an issue")
    body = d.get("body") or ""
    return IssueInfo(
        owner=owner, repo=repo, number=number, title=d.get("title") or "",
        body=body[:MAX_BODY_CHARS], body_truncated=len(body) > MAX_BODY_CHARS,
        state=d.get("state") or "", author=(d.get("user") or {}).get("login", ""),
        labels=[l.get("name", "") for l in d.get("labels", []) if isinstance(l, dict)],
        comments=int(d.get("comments") or 0), html_url=d.get("html_url") or "",
        created_at=d.get("created_at") or "",
    )


def fetch_repository_metadata(client: GitHubClient, owner: str, repo: str) -> RepoMetadata:
    _validate(owner, repo)
    logger.info("fetch_repository_metadata %s/%s", owner, repo)
    d = client.get_json(f"/repos/{owner}/{repo}")
    perms = d.get("permissions")
    return RepoMetadata(
        full_name=d.get("full_name") or f"{owner}/{repo}",
        default_branch=d.get("default_branch") or "main",
        clone_url=d.get("clone_url") or "", html_url=d.get("html_url") or "",
        private=bool(d.get("private")), archived=bool(d.get("archived")),
        language=d.get("language"), description=d.get("description") or "",
        has_issues=bool(d.get("has_issues", True)),
        permissions={k: bool(v) for k, v in perms.items()} if isinstance(perms, dict) else {},
    )


def list_repository_issues(client: GitHubClient, owner: str, repo: str, *, state: str = "open", limit: int = 30) -> list[dict]:
    """List repository issues (excluding pull requests)."""
    _validate(owner, repo)
    if state not in ("open", "closed", "all"):
        state = "open"
    per_page = max(1, min(int(limit), 100))
    items = client.get_json_list(f"/repos/{owner}/{repo}/issues?state={state}&per_page={per_page}")
    out = []
    for d in items:
        if not isinstance(d, dict) or "pull_request" in d:
            continue
        out.append({
            "number": int(d.get("number") or 0),
            "title": d.get("title") or "",
            "state": d.get("state") or "open",
            "author": (d.get("user") or {}).get("login", ""),
            "labels": [l.get("name", "") for l in d.get("labels", []) if isinstance(l, dict)],
            "comments": int(d.get("comments") or 0),
            "html_url": d.get("html_url") or "",
            "created_at": d.get("created_at") or "",
        })
    return [i for i in out if i["number"] > 0]


def validate_repository_and_issue(client: GitHubClient, owner: str, repo: str, issue_number: int) -> tuple[RepoMetadata, IssueInfo]:
    """Validate repository access, issue existence, and token permissions before cloning/running."""
    _validate(owner, repo)
    try:
        meta = fetch_repository_metadata(client, owner, repo)
    except ToolError as exc:
        if exc.code == "not_found":
            raise ToolError(
                "repo_not_found",
                f"Repository '{owner}/{repo}' was not found or access was denied (private repository or missing Contents/Metadata permission).",
            ) from exc
        raise
    if meta.permissions and meta.permissions.get("pull") is False:
        raise ToolError("forbidden", f"GitHub token lacks read/pull access to '{owner}/{repo}'.")
    if not meta.has_issues:
        raise ToolError("issues_disabled", f"GitHub Issues are disabled on '{owner}/{repo}'.")
    try:
        issue = fetch_issue(client, owner, repo, issue_number)
    except ToolError as exc:
        if exc.code == "not_found":
            available: list[dict] = []
            try:
                available = list_repository_issues(client, owner, repo, state="all", limit=10)
            except ToolError:
                pass
            if available:
                nums = ", ".join(f"#{i['number']}" for i in available[:5])
                hint = f"Available issues in '{owner}/{repo}': {nums}."
            else:
                hint = f"'{owner}/{repo}' currently has 0 issues on GitHub (or your token lacks Issues: Read permission)."
            raise ToolError("issue_not_found", f"Issue #{issue_number} was not found in '{owner}/{repo}'. {hint}") from exc
        raise
    return meta, issue


def check_token_capabilities(meta: RepoMetadata) -> dict:
    perms = meta.permissions or {}
    can_push = perms.get("push")
    return {
        "private": meta.private,
        "archived": meta.archived,
        "can_read": perms.get("pull", True) if perms else True,
        "can_push": can_push if perms else None,
        "can_open_pr": (not meta.archived) and (can_push is not False),
    }


def find_open_pull_request(client: GitHubClient, owner: str, repo: str, head_branch: str) -> dict | None:
    """Existing open PR for `owner:head_branch` (makes PR creation idempotent)."""
    _validate(owner, repo)
    data = client.get_json_list(f"/repos/{owner}/{repo}/pulls?state=open&head={owner}:{head_branch}")
    return data[0] if data else None


def create_pull_request(client: GitHubClient, owner: str, repo: str, *, title: str, body: str,
                        head: str, base: str) -> dict:
    """Open a PR. Callers MUST have recorded explicit human approval first (enforced in the pipeline)."""
    _validate(owner, repo)
    if head == base or head in ("main", "master"):
        raise ToolError("invalid_branch", "refusing to open a PR from a protected/default branch")
    existing = find_open_pull_request(client, owner, repo, head)
    if existing:
        return {"number": existing["number"], "html_url": existing["html_url"], "created": False}
    d = client.post_json(f"/repos/{owner}/{repo}/pulls", {"title": title[:250], "body": body[:60000], "head": head, "base": base})
    return {"number": d.get("number"), "html_url": d.get("html_url", ""), "created": True}


def add_pull_request_comment(client: GitHubClient, owner: str, repo: str, number: int, body: str) -> dict:
    _validate(owner, repo)
    d = client.post_json(f"/repos/{owner}/{repo}/issues/{int(number)}/comments", {"body": body[:60000]})
    return {"id": d.get("id"), "html_url": d.get("html_url", "")}
