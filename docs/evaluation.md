# Evaluation framework

## Layout (`benchmarks/`)
- `sample_repos/<id>/` buggy repo + visible regression tests (the only thing an agent receives)
- `bug_cases/<id>.json` issue text, acceptance criteria, relevant files
- `hidden_tests/<id>/` `test_acceptance.py` + `reference.patch` (private to the evaluator)
- `manifest.json` SHA-256 of repos, hidden tests, and the evaluated trees
- `authoring/` the single source of truth (`tasks_data.py`) and `build.py` (regenerates everything; a test checks the committed files are byte-identical to a regeneration)
- `results/` reports from REAL runs only

20 tasks: 10 categories x 2 (validation, off-by-one, sorting, exception handling, API status codes, data transformation, boundaries, null checks, filtering, business logic); 7 easy / 10 medium / 3 hard. Plain `unittest`, no dependencies.

## Validity guarantees (all enforced by tests)
1. Visible tests PASS on the buggy code (they do not reveal the bug).
2. Hidden tests FAIL on the buggy code for a behavioural reason (import/syntax/name errors are rejected), and PASS with the reference patch.
3. The reference patch touches exactly the declared relevant files.
4. Hidden tests/patches are never copied into the agent workspace; a canary string proves they are absent from everything the agent or the issue text can see.
5. At scoring time the ORIGINAL `tests/` directory is restored (rewriting or deleting visible tests gains nothing) and hidden tests are injected only then. Interpreter-hook files (`sitecustomize.py`, `conftest.py`, `*.pth`), stdlib-shadowing modules, and writes to `hidden_tests/` are violations and the tree is never executed.

## Scoring
- **tests passing** = original regression tests AND hidden acceptance tests pass, with no sandbox failure and no violation.
- **issue resolved** = tests passing AND Reviewer approved. `null` when the runner has no Reviewer (never assumed true).
- Unrelated modifications = changed files outside the task's relevant files and `tests/`.
- Retries, reviewer verdict and tokens come from the runner (`AgentRunRecord`); `None` means not measured. Token totals are only reported if every LLM call reported usage (`TokenMeter`). Cost needs operator-supplied pricing (`--price-in/--price-out`); there are no built-in prices. Run time is measured by the harness.

## Running
```bash
cd backend
python3 -m app.evaluation.cli validate --executor docker        # prove the benchmark is sound (container isolation)
python3 -m app.evaluation.cli run --runner noop --executor docker
python3 -m app.evaluation.cli run --runner oracle --executor docker
```
`--executor host-trusted` exists for machines without Docker: it runs ONLY byte-exact, hash-verified fixtures and refuses anything else (symlinks, any modified file). **Agent output must always use `--executor docker`.**

## Plugging in the real agent
Implement `AgentRunner.run(RunnerInput) -> AgentRunRecord` (wrap the LLM in `TokenMeter`), then call `run_benchmark(runner, tasks, SandboxExecutor(), has_reviewer=True)` and `build_report`/`write_report`. The CLI has no `agent` runner yet because the Planner, Coder and Reviewer are not implemented.

## Limits
n=20 gives wide intervals (a 20/20 result still has a 95% Wilson lower bound of ~84%). Tasks are small synthetic single-file bugs, not real-world repositories; strong results here do not predict performance on large codebases. Hidden tests cannot prove an agent did not special-case inputs; that is the Reviewer's job.
