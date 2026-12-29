# State

Baseline: branch `main`, commit `8a0fdf0`.
Next unit: U03.
Last commit: 5a8383e.

## Known defects at baseline
- Short positions reserve no collateral, so equity and cash are inflated.
- Rehydrated positions do not reduce cash; realized PnL is not restored.
- `RiskManager.update_state` has no production caller.
- `FeatureStore.label_pending` has no production caller.
- Several metric emitters have no production caller.

## Owner items
Redis configuration, operator register sections 13 and 14, quarantined BTC/USDT 1d model, push or backup of local commits.

## Handoff log
Append one block per session:

### Unit: <id and title>
Status:
Work done:
Evidence (tests and results):
Decisions and reasons:
Reference commit:
Remaining work and blockers:
Next step:

### Unit: U00 Prepare and stop safely
Status: DONE
Work done: Saved `docs/agent/INSTRUCTIONS.md`, `docs/plan.md` and `docs/state.md` unchanged; created `docs/decisions/` with `docs/decisions/U00.md`; referenced `docs/agent/INSTRUCTIONS.md` from `CLAUDE.md`. Baseline recorded: branch `main`, HEAD `8a0fdf0`, clean tree, no bot process (`C:\ME\yujtrade-venv-313` absent; manifest PIDs 18868 and 27212 not running), soak start `2026-12-25T18:51:43.189498+00:00` (commit `81a0341`), `runs/soak/daily.log` had 4 runs (2026-12-25..27 exit 1 no evidence, 2026-12-28 exit 3 path not found). Disabled scheduled task `YujTradeSoakDailyCompare` (state Disabled). Copied `runs/`, `artifacts/`, `models/`, `config.json` to `C:\ME\YujTrade-backups\consolidation-20261228T234403Z\`; `manifest.sha256` covers 1279 files and `sha256sum -c manifest.sha256 --quiet` exits 0. Marked the 2026-12-25 soak window void in `docs/open_issues.md`.
Evidence (tests and results): `.venv/Scripts/python.exe -m pytest -m "not slow and not ml" -q` -> exit 0, `2864 passed, 5 skipped, 20 deselected` (925.73s); coverage `--cov=domain --cov-report=term-missing` -> exit 0, domain `TOTAL 2082 119 94%`, `2864 passed, 5 skipped, 20 deselected`; `.venv/Scripts/python.exe -m pytest -m slow -q --basetemp=/tmp/yuj_slow_basetemp_1` -> exit 0, `20 passed, 2869 deselected` (691.67s; plain `-m slow -q` without basetemp exited 1 after all 20 dots because the sandbox bulk-delete guard blocked pytest's session-end removal of the 3359-file temp basetemp); `ruff check .` exit 0 (`All checks passed!`); `ruff format --check .` exit 0 (`432 files already formatted`); `mypy domain` exit 0 (`Success: no issues found in 19 source files`); docs tests `tests/unit/scripts/test_doc_style.py tests/unit/docs` -> 11 passed; golden SHA-256 unchanged (`backtest_baseline` `d17e604f...`, `backtest_cost_v2_baseline` `a533b2ad...`, `signals_baseline` `5fb62233...`). No pre-existing failure.
Decisions and reasons: 2026-12-25 soak window is void (bot not running, comparison no evidence then exit 3, task disabled); backup is kept outside the repo with a verified manifest; `docs/decisions/U00.md` holds the record.
Reference commit: 65a114f
Remaining work and blockers: none for U00. Out-of-scope findings: `C:\ME\yujtrade-venv-313` (used by `runs/soak/daily_compare.cmd`) does not exist, so the old daily comparison cannot run; `Main/Scripts/python.exe` fails (missing base `C:\Program Files\Python313\python.exe`), `.venv` works (Python 3.13.17, pytest 9.1.1); `logs/app.log` ends 2026-12-26 with `KeyEncryptor` salt/password errors; `AGENTS.md` was modified in the working tree during the session by something outside this unit and was left unstaged.
Next step: U01 Short position accounting.

### Unit: U01 Short position accounting
Status: DONE
Work done: `trading/paper_trading.py:fill_order` now reserves `filled_qty * fill_price` as collateral for both long and short fills instead of `0.0` for shorts; `PortfolioManager.equity` and `close_position` already use `quantity * (2 * entry - price)` and needed no change. Checked all `open_position` callers: `fill_order` is the only production caller; rehydration still inserts positions directly without reducing cash (U02 scope). Added `tests/unit/trading/test_short_accounting.py` (long open, short open at 50000/45000, short flat close, short close at 45000/55000), `exposure_pct` tests for short and mixed books in `tests/unit/trading/test_portfolio.py`, and one short fill through a real `TradingService` with a fake provider in `tests/unit/services/test_paper_execution.py`. Updated README/CLAUDE test counts to 2872. No existing test encoded the old behavior, so none was changed.
Evidence (tests and results): Test-first: targeted files before the fix -> exit 1, `5 failed, 29 passed` (short open, flat close, close at 45000, close at 55000, TradingService short fill); after the fix -> exit 0, `34 passed`. Gate 1 `.venv/Scripts/python.exe -m pytest -m "not slow and not ml" -q --basetemp=/tmp/yuj_u01_default_1` -> exit 0, `2872 passed, 5 skipped, 20 deselected` (1003.96s); plain run without basetemp completed all dots then hit the sandbox bulk-delete guard on pytest's temp cleanup, so the fresh-basetemp run is the gate result. Gate 2 `.venv/Scripts/python.exe -m pytest -m "not slow and not ml" --cov=domain --cov-report=term-missing --basetemp=/tmp/yuj_u01_cov_1 -q` -> exit 0, `2872 passed, 5 skipped, 20 deselected`, domain `TOTAL 2082 119 94%` (1374.02s). Gate 3 `.venv/Scripts/python.exe -m pytest -m slow -q --basetemp=/tmp/yuj_u01_slow_1` -> exit 0, `20 passed, 2877 deselected` (603.61s; run once because paper trading is outside the risk/signal/data/backtest/modeling list). `ruff check .` exit 0 (`All checks passed!`); `ruff format --check .` exit 0 (`433 files already formatted`); `mypy domain` exit 0 (`Success: no issues found in 19 source files`); docs tests `tests/unit/scripts/test_doc_style.py tests/unit/docs` -> `11 passed`. Golden SHA-256 unchanged (`backtest_baseline` `d17e604f...`, `backtest_cost_v2_baseline` `a533b2ad...`, `signals_baseline` `5fb62233...`).
Decisions and reasons: recorded in `docs/decisions/U01.md`. Short fills reserve notional collateral like longs; the existing short equity and close formulas already equal collateral plus directional PnL. Rehydration stays untouched for U02.
Reference commit: 58193b8
Remaining work and blockers: none for U01. Out-of-scope findings: none new.
Next step: U02 Portfolio state from ledger.

### Unit: U02 Portfolio state from ledger
Status: DONE
Work done: `services/trading_service.py:rehydrate_paper_positions` now loads open and closed rows from `PaperLedger`, sets cash to `initial_cash + sum(closed.pnl - opened.fee) - sum(open quantity * entry_price + fee)` and realized PnL to `sum(closed.pnl - opened.fee) - sum(open fee)`, restores position `signal_id`, `risk_amount` and `fees_paid`, and assigns the values so restoring twice changes nothing. `execute_signal` sets `order.signal_id` before the fill so live and restored positions match. A ledger read error sets `_paper_positions_error`; `initialize` continues but `execute_signal` refuses entries with `portfolio_state_unavailable`. `PaperTradingEngine.cancel_order` now rolls back a filled or partial order (position removed, cash and realized PnL restored, trade history and fill estimates cleared), so `append_order -> None` leaves cash and positions unchanged. `resolve_position_with_candles` returns `exit_fee`; `resolve_open_paper_positions` stores exit fee in `paper_positions_closed.fee` and funding in `funding` with `pnl` unchanged, and counts only appended closes. `PaperLedger.load_closed_positions` returns `entry_fee` from the joined opened row; old rows are not rewritten. Added `tests/unit/services/test_portfolio_state.py` (empty, open long, open short, mixed, partial fill, closed win, closed loss, funding charged, new fee/funding columns, legacy row reconstruction, restore twice, read-error blocking, resolve once, initial_cash effect), `tests/unit/trading/test_paper_order_rollback.py`, and one rollback test in `tests/unit/services/test_paper_execution.py`. Updated README/CLAUDE test counts to 2889; documented the ledger formulas, `portfolio_state_unavailable` and the `initial_cash` reconstruction effect in `docs/runbook.md`, `docs/architecture.md` and `docs/reference.md`.
Evidence (tests and results): Test-first: targeted new tests before the fix -> exit 1, `15 failed, 2 passed` (state mismatches, read error, fee/funding columns, append_order rollback, cancel_order rollback); after the fix -> exit 0, `56 passed` on the focused set. Gate 1 `.venv/Scripts/python.exe -m pytest -m "not slow and not ml" -q --basetemp=/tmp/yuj_u02_default_1` -> exit 0, `2889 passed, 5 skipped, 20 deselected` (1012.03s). Gate 2 `.venv/Scripts/python.exe -m pytest -m "not slow and not ml" --cov=domain --cov-report=term-missing --basetemp=/tmp/yuj_u02_cov_1 -q` -> exit 0, `2889 passed, 5 skipped, 20 deselected`, domain `TOTAL 2082 119 94%` (1973.82s). Gate 3 `.venv/Scripts/python.exe -m pytest -m slow -q --basetemp=/tmp/yuj_u02_slow_1` -> exit 0, `20 passed, 2894 deselected` (373.95s; run once because paper trading is outside the risk/signal/data/backtest/modeling list). `ruff check .` exit 0 (`All checks passed!`); `ruff format --check .` exit 0 (`435 files already formatted`); `mypy domain` exit 0 (`Success: no issues found in 19 source files`); docs tests `tests/unit/scripts/test_doc_style.py tests/unit/docs` -> `11 passed`. Golden SHA-256 unchanged (`backtest_baseline` `d17e604f...`, `backtest_cost_v2_baseline` `a533b2ad...`, `signals_baseline` `5fb62233...`).
Decisions and reasons: recorded in `docs/decisions/U02.md`. The ledger is the sole portfolio source; reconstruction uses `pnl - opened.fee` so old closing rows with funding in `fee` still reconstruct correctly, while new rows split exit fee and funding. Read errors fail closed instead of treating the ledger as empty. `cancel_order` reverses a fill because `append_order` runs after the fill and returns `None` on a duplicate.
Reference commit: 5a8383e
Remaining work and blockers: none for U02. Out-of-scope findings: none new.
Next step: U03 Effective loss limits.
