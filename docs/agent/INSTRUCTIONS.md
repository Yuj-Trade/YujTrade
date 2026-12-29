# Agent Instructions

Permanent rules for every session. Project memory lives in files and git, not in chat history.

## Objective
Make existing capabilities correct and fully wired. No new features, no capability activation, no automatic paper execution (`/paper` stays manual).

## Session protocol
Start:
1. Read `docs/agent/INSTRUCTIONS.md`, `docs/plan.md`, `docs/state.md` and the decision files of the units you depend on.
2. Check reality: branch `main`, `git status`, HEAD against the last commit in `docs/state.md` (only state or docs commits may sit on top), bot processes.
3. Confirm each dependency is `DONE` and rerun its targeted tests.
4. On any contradiction: stop, change nothing, report it.

During: run the whole unit without asking questions. Stay inside its scope. Record out-of-scope findings in `docs/state.md`. Record important decisions immediately in `docs/decisions/<unit-id>.md`. When a choice is ambiguous, prefer the option that rejects a trade over the one that allows it.

End: run the gate, update `docs/plan.md` status and `docs/state.md` handoff, commit, report. Do not start the next unit.

## Status values
`TODO` not started. `IN_PROGRESS` partial. `BLOCKED` stopped by a named obstacle. `DONE` every gate condition holds.

## Git
- Work and commit only on `main`. No branches, rebase, amend, push or tag.
- One focused commit for the unit's changes, then one `docs(state): <unit-id>` commit with the handoff.
- Never stage files you did not change for this unit.

## Code
- Test first. Save the failing output, then show the same test passing.
- Add one end-to-end test through the real composition root (`create_trading_stack` or `TradingService`), faking only network I/O.
- No comments or docstrings in production code. Respect layer contracts. Add an OpenSpec change where repository rules require one.
- Update related tests, docs and test counts in the same commit.
- Do not change indicator formulas, `LONG_TERM_CONFIG`, golden JSON or committed flag defaults. If a golden file would change, stop that change and mark the unit `BLOCKED`.

## Safety
- `model_learning.enabled=false`. No network training. `xgboost:BTC/USDT:1d` stays quarantined.
- `exchange_live_enabled=false`, `execution_dry_run=true`.
- Do not edit `.env`, rotate keys or delete data. Never print secrets, URLs or hostnames.
- Never rerun or tune on the consumed holdout slice.
- Tests and probes use temporary directories and never write `runs/`, `models/`, `artifacts/` or `logs/app.log`.
- Irreversible actions need explicit owner approval.

## Gate (after every code change)
1. `python -m pytest -m "not slow and not ml" -q`
2. `python -m pytest -m "not slow and not ml" --cov=domain --cov-report=term-missing` (at least 90%)
3. `python -m pytest -m slow -q` (twice if risk, signal, data, backtest or modeling code changed)
4. `ruff check .`, `ruff format --check .`, `mypy domain`
5. Golden hashes unchanged.

Report command, exit code and summary line. Never report a check as passed if it was not run. A failed gate means the unit is not `DONE`; restore only your own uncommitted changes and record the evidence.
