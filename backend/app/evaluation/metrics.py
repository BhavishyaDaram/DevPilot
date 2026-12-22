"""Aggregate benchmark metrics. Unmeasured values remain None (rendered as 'n/a')."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Pricing:
    """USD per million tokens supplied by the operator."""
    input_per_mtok: float
    output_per_mtok: float


def wilson(successes: int, n: int, z: float = 1.96) -> list | None:
    if n == 0:
        return None
    p = successes / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def _mean(vals: list) -> float | None:
    return round(sum(vals) / len(vals), 4) if vals else None


def _is_success(result) -> bool:
    return result.resolved if result.resolved is not None else result.tests_only_resolved


def aggregate(results: list, pricing: Pricing | None = None) -> dict:
    n = len(results)
    strict = [r.resolved for r in results]
    resolution = None if n == 0 or any(x is None for x in strict) else sum(strict)
    tests_pass = sum(r.tests_ok and not r.violations and not r.sandbox_failed for r in results)
    with_retries = [r for r in results if r.retries_used is not None]
    reviewed = [r for r in results if r.reviewer_approved is not None]
    with_tokens = [r for r in results if r.input_tokens is not None and r.output_tokens is not None]
    costs = [
        (r.input_tokens * pricing.input_per_mtok + r.output_tokens * pricing.output_per_mtok) / 1e6
        for r in with_tokens
    ] if pricing else []
    unrelated = [len(r.unrelated_files) for r in results]

    def breakdown(key: str) -> dict:
        out = {}
        for group_key in sorted({getattr(r, key) for r in results}):
            group = [r for r in results if getattr(r, key) == group_key]
            resolved_vals = [r.resolved for r in group]
            out[group_key] = {
                "n": len(group),
                "tests_passing": sum(r.tests_only_resolved for r in group),
                "resolved": None if any(x is None for x in resolved_vals) else sum(resolved_vals),
            }
        return out

    return {
        "n_tasks": n,
        "issue_resolution_rate": _rate(resolution, n) if resolution is not None else None,
        "issue_resolution_ci95": wilson(resolution, n) if resolution is not None else None,
        "tests_passing_rate": _rate(tests_pass, n),
        "tests_passing_ci95": wilson(tests_pass, n),
        "first_attempt_success_rate": _rate(
            sum(_is_success(r) and r.retries_used == 0 for r in with_retries),
            len(with_retries),
        ),
        "avg_retries": _mean([r.retries_used for r in with_retries]),
        "tasks_with_retry_data": len(with_retries),
        "reviewer_acceptance_rate": _rate(sum(r.reviewer_approved for r in reviewed), len(reviewed)),
        "tasks_reviewed": len(reviewed),
        "avg_execution_seconds": _mean([r.duration_seconds for r in results if r.duration_seconds is not None]),
        "avg_input_tokens": _mean([r.input_tokens for r in with_tokens]),
        "avg_output_tokens": _mean([r.output_tokens for r in with_tokens]),
        "tasks_with_token_data": len(with_tokens),
        "avg_cost_usd": _mean(costs),
        "unrelated_modification_rate": _rate(sum(u > 0 for u in unrelated), n),
        "avg_unrelated_files": _mean(unrelated),
        "sandbox_failure_rate": _rate(sum(r.sandbox_failed for r in results), n),
        "tasks_with_violations": sum(bool(r.violations) for r in results),
        "agent_errors": sum(r.agent_error is not None for r in results),
        "by_category": breakdown("category"),
        "by_difficulty": breakdown("difficulty"),
    }
