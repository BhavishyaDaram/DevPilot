"""Pure routing logic for the validation and debug retry loop."""
from __future__ import annotations

MAX_RETRIES = 3


def next_step(
    status: str,
    retries_used: int,
    fixable_by_coder: bool = True,
    max_retries: int = MAX_RETRIES,
) -> str:
    if status == "passed":
        return "review"
    if status == "sandbox_error":
        return "stop_sandbox_error"
    if not fixable_by_coder:
        return "stop_environment"
    if retries_used >= max_retries:
        return "stop_retries_exhausted"
    return "debug"
