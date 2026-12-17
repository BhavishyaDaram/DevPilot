from __future__ import annotations

from dataclasses import asdict, dataclass, field

from app.agents.llm_json import AgentOutputError
from app.tools.base import ToolError, resolve_in_workspace

MAX_FILES, MAX_CHANGES, MAX_EDITS, MAX_EDIT_CHARS = 10, 20, 10, 100_000


def _str(d: dict, key: str, required: bool = True, limit: int = 4000) -> str:
    v = d.get(key, "")
    if not isinstance(v, str) or (required and not v.strip()):
        raise AgentOutputError(f"'{key}' must be a non-empty string")
    return v[:limit]


def _strlist(d: dict, key: str, required: bool = False, cap: int = 20, limit: int = 1000) -> list:
    v = d.get(key, [])
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise AgentOutputError(f"'{key}' must be a list of strings")
    if required and not v:
        raise AgentOutputError(f"'{key}' must contain at least one item")
    return [x[:limit] for x in v[:cap]]


@dataclass
class Plan:
    issue_summary: str
    root_cause: str
    relevant_files: list
    proposed_changes: list          # [{"file","description"}]
    test_strategy: str
    risks: list = field(default_factory=list)
    acceptance_criteria: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def parse_plan(d: dict, workspace=None) -> Plan:
    files = _strlist(d, "relevant_files", True, MAX_FILES, 300)
    if workspace is not None:
        for f in files:
            try:
                if not resolve_in_workspace(workspace, f).is_file():
                    raise AgentOutputError(f"relevant file does not exist: {f}")
            except ToolError as exc:
                raise AgentOutputError(f"relevant file path rejected ({f}): {exc.code}")
    changes = d.get("proposed_changes")
    if not isinstance(changes, list) or not changes or not all(isinstance(c, dict) for c in changes):
        raise AgentOutputError("'proposed_changes' must be a non-empty list of {file, description}")
    clean = []
    for c in changes[:MAX_CHANGES]:
        f, desc = c.get("file"), c.get("description")
        if not isinstance(f, str) or not isinstance(desc, str) or not f.strip() or not desc.strip():
            raise AgentOutputError("each proposed change needs string 'file' and 'description'")
        if workspace is not None:
            try:
                resolve_in_workspace(workspace, f)
            except ToolError as exc:
                raise AgentOutputError(f"proposed change path rejected ({f}): {exc.code}")
        clean.append({"file": f[:300], "description": desc[:1000]})
    return Plan(_str(d, "issue_summary"), _str(d, "root_cause"), files, clean, _str(d, "test_strategy"),
                _strlist(d, "risks"), _strlist(d, "acceptance_criteria", True))


@dataclass
class ChangeSet:
    summary: str
    edits: list

    def to_dict(self) -> dict:
        return asdict(self)


def parse_changes(d: dict) -> ChangeSet:
    edits = d.get("edits")
    if not isinstance(edits, list) or not edits:
        raise AgentOutputError("'edits' must be a non-empty list")
    if len(edits) > MAX_EDITS:
        raise AgentOutputError(f"too many edits ({len(edits)} > {MAX_EDITS}); make a smaller, targeted change")
    clean = []
    for e in edits:
        if not isinstance(e, dict) or e.get("op") not in ("edit", "create", "delete") or not isinstance(e.get("path"), str):
            raise AgentOutputError("each edit needs op (edit|create|delete) and a string path")
        need = {"edit": ("old_str", "new_str"), "create": ("content",), "delete": ()}[e["op"]]
        for k in need:
            if not isinstance(e.get(k), str):
                raise AgentOutputError(f"{e['op']} edit for {e['path']} needs string '{k}'")
            if len(e[k]) > MAX_EDIT_CHARS:
                raise AgentOutputError(f"'{k}' too large for {e['path']}")
        clean.append({"op": e["op"], "path": e["path"], **{k: e[k] for k in need}})
    return ChangeSet(_str(d, "summary", False, 1000), clean)


@dataclass
class LLMReview:
    approved: bool
    issues_found: list
    security_concerns: list
    missing_tests: list
    review_summary: str


def parse_review(d: dict) -> LLMReview:
    if not isinstance(d.get("approved"), bool):
        raise AgentOutputError("'approved' must be true or false")
    return LLMReview(d["approved"], _strlist(d, "issues_found"), _strlist(d, "security_concerns"),
                     _strlist(d, "missing_tests"), _str(d, "review_summary", False, 2000))
