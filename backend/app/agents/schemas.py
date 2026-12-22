from __future__ import annotations

from dataclasses import asdict, dataclass, field

from app.agents.llm_json import AgentOutputError
from app.tools.base import ToolError, resolve_in_workspace

MAX_FILES, MAX_CHANGES, MAX_EDITS, MAX_EDIT_CHARS = 10, 20, 10, 100_000


def _str(d: dict, key: str, required: bool = True, limit: int = 4000) -> str:
    val = d.get(key, "")
    if not isinstance(val, str) or (required and not val.strip()):
        raise AgentOutputError(f"'{key}' must be a non-empty string")
    return val[:limit]


def _strlist(d: dict, key: str, required: bool = False, cap: int = 20, limit: int = 1000) -> list:
    val = d.get(key, [])
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise AgentOutputError(f"'{key}' must be a list of strings")
    if required and not val:
        raise AgentOutputError(f"'{key}' must contain at least one item")
    return [x[:limit] for x in val[:cap]]


@dataclass
class Plan:
    issue_summary: str
    root_cause: str
    relevant_files: list
    proposed_changes: list
    test_strategy: str
    risks: list = field(default_factory=list)
    acceptance_criteria: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def parse_plan(d: dict, workspace=None) -> Plan:
    files = _strlist(d, "relevant_files", True, MAX_FILES, 300)
    if workspace is not None:
        for path in files:
            try:
                if not resolve_in_workspace(workspace, path).is_file():
                    raise AgentOutputError(f"relevant file does not exist: {path}")
            except ToolError as exc:
                raise AgentOutputError(f"relevant file path rejected ({path}): {exc.code}")

    changes = d.get("proposed_changes")
    if not isinstance(changes, list) or not changes or not all(isinstance(c, dict) for c in changes):
        raise AgentOutputError("'proposed_changes' must be a non-empty list of {file, description}")

    clean_changes = []
    for change in changes[:MAX_CHANGES]:
        path, desc = change.get("file"), change.get("description")
        if not isinstance(path, str) or not isinstance(desc, str) or not path.strip() or not desc.strip():
            raise AgentOutputError("each proposed change needs string 'file' and 'description'")
        if workspace is not None:
            try:
                resolve_in_workspace(workspace, path)
            except ToolError as exc:
                raise AgentOutputError(f"proposed change path rejected ({path}): {exc.code}")
        clean_changes.append({"file": path[:300], "description": desc[:1000]})

    return Plan(
        _str(d, "issue_summary"),
        _str(d, "root_cause"),
        files,
        clean_changes,
        _str(d, "test_strategy"),
        _strlist(d, "risks"),
        _strlist(d, "acceptance_criteria", True),
    )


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

    required_fields = {"edit": ("old_str", "new_str"), "create": ("content",), "delete": ()}
    clean_edits = []
    for edit in edits:
        if not isinstance(edit, dict) or edit.get("op") not in required_fields or not isinstance(edit.get("path"), str):
            raise AgentOutputError("each edit needs op (edit|create|delete) and a string path")
        needed = required_fields[edit["op"]]
        for key in needed:
            if not isinstance(edit.get(key), str):
                raise AgentOutputError(f"{edit['op']} edit for {edit['path']} needs string '{key}'")
            if len(edit[key]) > MAX_EDIT_CHARS:
                raise AgentOutputError(f"'{key}' too large for {edit['path']}")
        clean_edits.append({"op": edit["op"], "path": edit["path"], **{k: edit[k] for k in needed}})
    return ChangeSet(_str(d, "summary", False, 1000), clean_edits)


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
    return LLMReview(
        d["approved"],
        _strlist(d, "issues_found"),
        _strlist(d, "security_concerns"),
        _strlist(d, "missing_tests"),
        _str(d, "review_summary", False, 2000),
    )
