# DevPilot benchmark report - `oracle-reference-patch`

> **BASELINE RUN - not agent performance.** Validates the benchmark and harness only.

- Generated (UTC): 2026-12-08T04:17:40+00:00
- Runner kind: baseline - Applies the private reference patch. Proves the tasks are solvable and the harness scores a correct fix as correct. Not agent performance.
- Executor: `host-trusted-fixtures` - NO container. Only runs byte-exact, hash-verified benchmark fixtures authored in this repository.
- Benchmark: 20 tasks, sha256 `e579eb0a6d2a72d1...`

## Aggregate metrics

| Metric | Value |
|---|---|
| Issue resolution rate (tests + reviewer) | n/a |
| Tests-passing rate (visible + hidden) | 100.0% (95% CI 84-100%) |
| First-attempt success rate | n/a |
| Average retries | n/a |
| Reviewer acceptance rate | n/a |
| Average agent run time (s, harness-measured) | 0.002 |
| Average input / output tokens | n/a / n/a |
| Average cost (USD) | n/a |
| Unrelated-file modification rate | 0.0% |
| Average unrelated files changed | 0.00 |
| Sandbox failure rate | 0.0% |
| Tasks with tamper/security violations | 0 |
| Agent crashes | 0 |

## By category

| Group | Tasks | Tests passing | Resolved |
|---|---|---|---|
| api_status_codes | 2 | 2 | n/a |
| boundary_conditions | 2 | 2 | n/a |
| business_logic | 2 | 2 | n/a |
| data_transformation | 2 | 2 | n/a |
| exception_handling | 2 | 2 | n/a |
| filtering | 2 | 2 | n/a |
| input_validation | 2 | 2 | n/a |
| null_checks | 2 | 2 | n/a |
| off_by_one | 2 | 2 | n/a |
| sorting | 2 | 2 | n/a |

## By difficulty

| Group | Tasks | Tests passing | Resolved |
|---|---|---|---|
| easy | 7 | 7 | n/a |
| hard | 3 | 3 | n/a |
| medium | 10 | 10 | n/a |

## Per task

| Task | Difficulty | Regression | Hidden | Reviewer | Retries | Unrelated files | Violations |
|---|---|---|---|---|---|---|---|
| t01_email_validation | easy | passed | passed | n/a | n/a | 0 | 0 |
| t02_age_range | medium | passed | passed | n/a | n/a | 0 | 0 |
| t03_pagination_offset | easy | passed | passed | n/a | n/a | 0 | 0 |
| t04_moving_average_window | medium | passed | passed | n/a | n/a | 0 | 0 |
| t05_leaderboard_order | easy | passed | passed | n/a | n/a | 0 | 0 |
| t06_semver_sort | hard | passed | passed | n/a | n/a | 0 | 0 |
| t07_config_loading | medium | passed | passed | n/a | n/a | 0 | 0 |
| t08_retry_connection | medium | passed | passed | n/a | n/a | 0 | 0 |
| t09_create_user_status | easy | passed | passed | n/a | n/a | 0 | 0 |
| t10_get_item_status | medium | passed | passed | n/a | n/a | 0 | 0 |
| t11_flatten_nested | medium | passed | passed | n/a | n/a | 0 | 0 |
| t12_phone_normalisation | medium | passed | passed | n/a | n/a | 0 | 0 |
| t13_shipping_tiers | easy | passed | passed | n/a | n/a | 0 | 0 |
| t14_days_in_month | medium | passed | passed | n/a | n/a | 0 | 0 |
| t15_display_name_nulls | easy | passed | passed | n/a | n/a | 0 | 0 |
| t16_nested_lookup | medium | passed | passed | n/a | n/a | 0 | 0 |
| t17_product_price_filter | easy | passed | passed | n/a | n/a | 0 | 0 |
| t18_log_filtering | medium | passed | passed | n/a | n/a | 0 | 0 |
| t19_order_total_discount | hard | passed | passed | n/a | n/a | 0 | 0 |
| t20_loyalty_points | hard | passed | passed | n/a | n/a | 0 | 0 |

## Definitions and caveats

- **tests_passing**: visible regression tests (original copies) AND hidden acceptance tests pass, no sandbox failure, no tamper/security violation
- **issue_resolved**: tests_passing AND the Reviewer approved; null when the runner has no Reviewer
- BASELINE RUN: 'oracle-reference-patch' is not an AI agent. These numbers validate the benchmark and harness; they are NOT DevPilot agent performance.
- Executed WITHOUT a container: only hash-verified benchmark fixtures were run on the host. Agent output must use the docker executor.
- Small sample (n=20): see the 95% Wilson intervals; differences of a few tasks are not significant.
- n/a: issue resolution (no Reviewer in this runner).
- n/a: first-attempt success (runner reports no retry data).
- n/a: reviewer acceptance (no Reviewer).
- n/a: token usage (not reported by this runner).
- n/a: cost (needs both token data and operator-supplied pricing).
