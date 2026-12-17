"""Pure routing decisions for the validation loop (LangGraph-ready: no I/O)."""
from __future__ import annotations

MAX_RETRIES = 3


def next_step(status: str, retries_used: int, fixable_by_coder: bool = True, max_retries: int = MAX_RETRIES) -> str:
    if status == "passed":
        return "review"
    if status == "sandbox_error":
        return "stop_sandbox_error"      # infrastructure problem; retrying cannot help
    if not fixable_by_coder:
        return "stop_environment"        # dependency/environment failure; the Coder cannot fix it
    if retries_used >= max_retries:
        return "stop_retries_exhausted"
    return "debug"
