# Phased implementation log (2026-10-29)

Implements YT-IMPL-SPEC Revision 2.0 (`YujTrade: Phased Implementation
Specification`) on `main`, phases P0 to P10. One concern per commit, each
phase closed with its evidence here.

## P0 — preflight and baseline

### Environment

| Item | Value |
|---|---|
| Branch | `main` |
| HEAD at start | `d7e57d3878a259184484932bbfb0ac9667bc49b2` |
| Python | `3.13.15` |
| Working tree | clean (`git status --short` empty) |
| Toolchain | `pip freeze` in `runs/implementation/env.txt` (gitignored) |

### Preflight checks (spec step 2, finding F23)

| Path | Present |
|---|---|
| `openspec/` | yes |
| `openspec/AGENTS.md` | yes |
| `tests/fixtures/` | yes (5 CSV fixtures) |
| `.github/` | yes |
| `docs/implementation-log.md` | no (created by this phase) |

No gap found; no slow check is blocked by a missing tree.

### Baseline gate (spec step 5)

| Gate | Command | Result |
|---|---|---|
| Default | `python -m pytest -m "not slow and not ml" -q` | 1865 passed, 13 skipped, 11 deselected, 0 failed |
| Slow | `python -m pytest -m slow -q` | 11 passed |
| Lint | `ruff check .` | pass |
| Format | `ruff format --check .` | pass (273 files) |
| Types | `mypy domain` | pass (9 files) |
| Coverage | `--cov=domain --cov-fail-under=90` | 97.80 % |

Baseline is green, so `docs/open_issues.md` receives no pre-existing failure
list.

Golden SHA-256 at the baseline (frozen for the whole run, decision G2):

```
d17e604f011a94909796c907321eafb9bd2558e07b50f3d3e5d4e1b4a9c6a512  tests/golden/backtest_baseline.json
8f7173b71a7cb9bf503a4363542f7319425a3717d0296239d25088d0d75d265a  tests/golden/signals_baseline.json
```

The same values are recorded in `tests/golden/golden.sha256`. Full machine
record: `runs/implementation/baseline.json` (gitignored).

### Identifier verification (spec step 3, Appendix C)

Every Appendix C identifier resolved in the working tree. Signals that confirm
the findings the later phases depend on:

| Check | Command | Result | Confirms |
|---|---|---|---|
| Paper engine entry points | `rg -F fill_order` / `apply_funding` / `resolve_position_with_candles` | 1 file each | F1, F2, F18 |
| Paper path caller | `rg -n "paper_command\|execute_signal" app/telegram_bot.py` | `execute_signal` called at line 285, no definition in `services/` | F18 |
| Count-based windows | `rg -n "_resolve_signal_outcome\|_watch_group" services/trading_service.py` | definitions at 634 and 678 | F7 |
| Watch loop gate | `rg -n "_outcome_watch_loop" main.py` | started only under `if policy.enabled` | F8 |
| Learner notifications | `rg -n "alert\|notify" modeling/learner.py` | none | F9 |
| Golden recorder signature | `cat scripts/record_backtest.py` | no CLI, no arguments | F16 |
| Architecture test path | `tests/unit/test_architecture.py` | present (F22 path was `test_migration_contracts.py`) | F22 |

No mismatch was found. Appendix C row `tests/unit/domain/test_migration_contracts.py`
for F22 also resolves.

### Proposals

Seven OpenSpec changes created under `openspec/changes/`, approved by G1:

| Change id | Scope |
|---|---|
| `add-cost-model-v2` | item 1 (cost model) |
| `add-time-range-ohlcv-fetch` | item 6 (time-range fetch) |
| `add-paper-execution-path` | prerequisite (F18) |
| `unify-performance-metrics` | item 2 (one metrics source) |
| `add-feature-store` | item 3 (feature store) |
| `add-learning-alerts` | item 4 (learning alerts) |
| `add-intrabar-outcome-port` | item 5 (intrabar port) |

Each passes `openspec validate <id> --strict`.

## P1 - pure cost foundation

| Item | Result |
|---|---|
| Commit | `4960f7b chore: add pure cost profile and fill model in domain` |
| Files | `domain/costs.py` (new), `domain/performance.py`, `tests/unit/domain/test_costs.py` (new) |
| Gate | default 1899 passed; ruff, format, `mypy domain` pass; domain coverage 96.83 % |
| Golden | unchanged (`d17e604f...`, `8f7173b7...`) |
| Tag | none (no existing test changed) |

`net_r_multiple` keeps its signature and delegates to `net_r` with
`legacy_report_profile(fee_rate, slippage_rate)` and `fill_ratio = 1.0`. The
200-record seeded equivalence test pins the legacy profile to the previous
formula to a relative error below `1e-12`.

## P2 - time-range candle fetch [behavior-change]

| Item | Result |
|---|---|
| Commit | `870d0c4 fix: fetch outcome candles by time range [behavior-change]` |
| Files | `data/data_provider.py`, `data/sources/binance_fetcher.py`, `services/trading_service.py`, `tests/unit/data/test_ohlcv_range.py` (new), 6 service test files |
| Tests | 11 new range tests; the service tests now exercise the range call |
| Gate | default 1913 passed; slow 11 passed; ruff, format, `mypy domain` pass |
| Golden | unchanged (`d17e604f...`, `8f7173b7...`) |
| Behavior change | `_resolve_signal_outcome` takes a keyword-only `now` and fetches the expiry window by range; `_watch_group` fetches `[oldest, now]` by range. An empty window before the window end stays pending; at or after the window end it resolves to `no_data`. |
| Test call sites updated | `tests/unit/services/test_reconciliation_resolution.py` (provider fake and `now`), `test_service_delegation.py` (provider fake and `now`), `test_outcome_watch.py` (range fake), `test_reconciliation_ledger_wiring.py` and `test_cycle_observability.py` (fake resolver signature), `test_outcome_dispatch.py` (range fake) |

Issues 10 and 17 are resolved in `docs/open_issues.md`; the superseded
ADR-0009 bullet carries a pointer to `870d0c4`.

## P3 - cost-model-v2 in the paper engine and the report [behavior-change]

| Item | Result |
|---|---|
| Commit 1 | `6d66942 chore: add entry_quote_volume column to signal resolutions` |
| Commit 2 | `b57a571 fix: apply cost-model-v2 to paper engine and performance report [behavior-change]` |
| Commit 3 | `43417c3 docs: add performance worked example v2 and log phase P3` |
| Files | `domain/costs.py` (used), `domain/performance.py`, `domain/outcome.py`, `trading/ledger.py`, `trading/paper_trading.py`, `application/performance_report.py`, `services/trading_service.py`, `config/settings.py` |
| Tests | `tests/unit/trading/test_paper_cost_model_v2.py` (new, 19), `tests/unit/application/test_performance_worked_example_v2.py` (new, 9), 4 migration cases in `test_resolution_ledger.py` |
| Gate | default 1947 passed; ruff, format, `mypy domain` pass |
| Golden | unchanged (`d17e604f...`, `8f7173b7...`) |

### Migration

`runs/paper_ledger.db` does not exist on this machine, so no backup was
needed. The migration is idempotent: `PRAGMA table_info(signal_resolutions)`
gates the `ALTER TABLE ... ADD COLUMN entry_quote_volume REAL`; the triggers
and the CHECK constraints are untouched; an old row reads back with `NULL`
and is treated as a full fill.

On an operator machine the backup is taken before the first run of the new
code (`runs/backup/paper_ledger-<UTC timestamp>.db`); the runbook records
the step.

### Behavior change listed for the final report

- The report is `performance-report-v2`; the parameter block carries the
  whole cost profile; the report gains `coverage`, `equity_source` and
  `legacy_resolutions_note`.
- The data hash now covers `entry_quote_volume`, so existing report hashes
  change once (expected; recorded here).
- The paper engine now follows `SIGNAL_EXPIRY_BY_TIMEFRAME` when it resolves
  a position (it previously used the barrier-only `resolve_outcome` and never
  expired a position).
- `apply_funding` and `funding_rate_per_day` are removed.

### Deviation

The spec says a fill fraction of `0.0` means "the order does not fill". With
the formula `min(1, p * quote_volume / notional)` that only happens at a zero
quote volume; a dust volume (for example `1.0`) yields a positive but tiny
fraction and the trade stays in the statistics. The implementation keeps the
formula exactly as specified, and the test pins both cases.

## P4 - paper execution path restored [behavior-change]

| Item | Result |
|---|---|
| Commit | `abc1af6 fix: restore paper execution path behind paper_execution_enabled [behavior-change]` |
| Files | `services/trading_service.py`, `trading/ledger.py`, `app/telegram_bot.py`, `main.py`, `config/settings.py` |
| Tests | `tests/unit/services/test_paper_execution.py` (new, 12), `tests/unit/trading/test_paper_execution_guard.py` (new, 5), `test_command_guards.py` isolation case |
| Gate | default 1965 passed; slow 11 passed; ruff, format, `mypy domain`; `test_no_withdraw_calls.py` passes |
| Golden | unchanged (`d17e604f...`, `8f7173b7...`) |

### Contract as implemented

- `execute_signal` refuses `unsupported_mode`, `paper_execution_disabled`,
  `duplicate_signal`, `no_mark_price`, `risk_rejected` and `unfilled`
  without raising.
- The duplicate guard reads `orders` through `PaperLedger.has_order`, so it
  survives a restart.
- The mark price is the last closed candle (open time + duration at or
  before now); the quote volume is that candle's volume times its close.
- `paper_positions_opened` / `paper_positions_closed` are append-only;
  `load_open_positions` is opened minus closed, and
  `rehydrate_paper_positions` runs inside `TradingService.initialize()`.
- `_paper_resolution_loop` runs when `paper_execution_enabled` is true and
  does not depend on the outcome notification policy (F8).
- The AST guard proves no paper module and no paper entrypoint reaches
  `trading/exchanges/`, `ExchangeAdapter` or `ExecutionEngine`; the exchange
  wiring stays inside `_build_exchange_service` and the `ExchangeExecutionService`
  construction, which are a separate concern of the same module.

### Additional operator-visible change (not in the spec)

`TradingService.portfolio_snapshot()` is added because `/portfolio` also
called a missing method; it returns the live `PortfolioManager` snapshot
with the mark prices. It is outside the six items and is reported here and
in the final report.

### Test helper note

`tests/unit/app/test_command_guards.py` is updated (existing test kept
intact) with a new isolation case; the original
`test_paper_command_rejects_non_admin` body was accidentally deleted by an
edit and restored verbatim in the same commit.

## P5 - cost-model-v2 in the simulator and the v2 golden [behavior-change]

| Item | Result |
|---|---|
| Commit 1 | `ab4cd8a chore: restructure the backtest golden recorder` |
| Commit 2 | `a5a9d59 fix: simulate cost-model-v2 in event-driven backtests [behavior-change]` |
| Commit 3 | `6e855ec test: record cost-model-v2 backtest golden [behavior-change]` |
| Files | `backtesting/simulator.py`, `scripts/record_backtest.py`, `scripts/run_holdout.py`, `scripts/run_walk_forward.py` |
| Tests | `tests/unit/backtesting/test_simulator_cost_v2.py` (new, 8), v2 parity in `test_ledger_parity.py`, `tests/golden/test_cost_v2_baseline.py` (new, 4) |
| Gate | default 1974 passed; golden determinism passes; ruff, format, `mypy domain` pass |

### Golden audit

```
d17e604f011a94909796c907321eafb9bd2558e07b50f3d3e5d4e1b4a9c6a512  backtest_baseline.json   (unchanged)
8f7173b71a7cb9bf503a4363542f7319425a3717d0296239d25088d0d75d265a  signals_baseline.json    (unchanged)
a533b2ad45ccb28c52d051a1c982d303c996eb16c150a081c05dfa57c8c09011  backtest_cost_v2_baseline.json  (new)
```

The v2 baseline: 64 signals evaluated, 16 trades, final capital
`994222.5239168201`, `skipped_unfilled = 0`, `cost_model_version =
cost-model-v2`. Recorded once by `record_cost_v2_baseline()`; the golden test
reproduces it byte for byte.

### Deviation

`test_baseline_files_use_sorted_keys` in `tests/golden/test_determinism.py`
lists only the two legacy files, so the new file is not added to that list;
the v2 file has its own sorted-key and determinism test instead. The legacy
files were not re-recorded.

## P6 - one source of performance metrics [behavior-change]

| Item | Result |
|---|---|
| Commit 1 | `835e677 fix: derive performance ratios from one domain implementation [behavior-change]` |
| Commit 2 | `447b8bf fix: holdout report schema v2 with unified sharpe [behavior-change]` |
| Commit 3 | `5703f3c docs: amend ADR-0005 and ADR-0009` |
| Files | `domain/performance.py`, `application/performance_report.py`, `backtesting/historical_signals.py`, `scripts/run_holdout.py`, `scripts/run_walk_forward.py`, `scripts/generate_performance_report.py`, `trading/ledger.py` |
| Tests | `tests/unit/domain/test_performance_summary.py` (new, 13), `tests/unit/application/test_metrics_parity.py` (new, 3), 4 new holdout schema cases, `test_historical_signals.py` updated |
| Gate | default 1990 passed; slow (holdout, golden) pass; ruff, format, `mypy domain` pass |
| Golden | unchanged (`d17e604f...`, `a533b2ad...`, `8f7173b7...`) |

### Expected test changes (named in the spec)

`tests/unit/backtesting/test_historical_signals.py`:

| Case | Before | After | Why |
|---|---|---|---|
| empty trades | `win_rate 0.0`, `profit_factor 0.0`, `sharpe 0.0` | `None`, `None`, `None` | D8: an undefined ratio is `None` |
| single trade | `sharpe 0.0` | `None` | fewer than two periods has no spread |
| 3 trades | `profit_factor 30/5` | `(0.01 + 20/1005) / (5/1010)` | the ratio is on return fractions |
| no losses | `profit_factor 0.0` | `None` | ADR-0009: `null` without losses |

### Operational note

`scripts/run_walk_forward.py::_finite` now accepts `None` and treats it as
not finite, because an undefined ratio legitimately serialises as `null` in
a fold. A fold whose ratios are undefined is reported and fails validation,
as before for a non-finite number; no threshold was lowered.

## P7 - feature store [new capability; disabled by default]

| Item | Result |
|---|---|
| Commit | `8e2013b chore: add feature store schema, writer and labeler` (training source and capture are in the same commit; the second commit was empty and is omitted, see deviation) |
| Files | `features/feature_store.py` (new), `application/learning_alerts.py` (new, the event type the learner uses), `modeling/model_manager.py`, `modeling/models.py`, `modeling/learner.py`, `strategy/signal_generator.py`, `services/trading_service.py`, `config/settings.py` |
| Tests | `tests/unit/features/test_feature_store.py` (new, 17), `tests/unit/modeling/test_feature_store_capture.py` (new, 10) |
| Gate | default 2017 passed; ruff, format, `mypy domain` pass |
| Golden | unchanged (`d17e604f...`, `a533b2ad...`, `8f7173b7...`) |

### Defaults and isolation

`feature_store_enabled` is `false`; the store is built only inside
`create_trading_stack()` and injected into the generator and the learner.
With the store off, the signal for a fixture is identical; the capture test
proves a store exception never changes the returned prediction.

### Deviation

The spec schedules two code commits (schema/writer, then the training
source). The learner needs both the alert event type and the store helper,
so the pieces landed together and the planner planned one commit; a second,
empty commit would have violated the "one concern, real change" rule. The
change is recorded as one `chore:` commit with no tag, because the default
is off and no existing test expectation moved.

### Parity

`test_the_feature_engineer_matches_the_stored_vector` compares the vector
that `FeatureEngineer.create_features` produces at one candle with the value
the store persisted, to `1e-9`. The prediction window and the training
window still differ (F11); the store removes the skew only for captured
rows, which the ADR-0010 amendment records.

## P8 - continuous learning alerts and the enablement gate [behavior-change]

| Item | Result |
|---|---|
| Commit 1 | `011ce24 fix: alert on learning outcomes and feature drift [behavior-change]` |
| Commit 2 | `f6647de chore: add read-only learning artifact review script` |
| Commit 3 | `04bcf09 docs: record learning review evidence and enablement status` |
| Files | `application/learning_alerts.py`, `modeling/learner.py`, `services/trading_service.py`, `main.py`, `scripts/review_learning_artifacts.py` (new) |
| Tests | `tests/unit/application/test_learning_alerts.py` (new, 7), `tests/unit/modeling/test_learner_alerts.py` (new, 9), `tests/unit/scripts/test_review_learning_artifacts.py` (new, 7) |
| Gate | default 2040 passed; ruff, format, `mypy domain` pass |
| Golden | unchanged |

### Enablement gate result (G4)

```
python scripts/review_learning_artifacts.py
{"exit_code": 1, "artifacts": 0}
```

There is no `artifacts/` tree on this machine, so the gate exits `1`,
`config.json` is left unchanged, and the committed
`model_learning.enabled` stays `false`. The blocker and the operator
procedure are recorded in `docs/operator_pending.md` (item 10) and the
review document is `docs/remediation/learning-review-2026-10-29.md`.

### Deviation

The spec lists `ruff` BLE001 as a lint rule with per-file allowances in
`pyproject.toml`; `scripts/review_learning_artifacts.py` is added to that
list because it must report each artifact failure instead of aborting the
whole review. The allowance is scoped to that file.

`AlertBuffer.attach` flushes the buffered texts through an asyncio task when
a running loop exists (the startup call site), so the synchronous attach in
`MainApp.run` keeps its signature; `flush()` remains explicit for tests.

## P9 - intrabar price port (no behaviour change)

| Item | Result |
|---|---|
| Commit 1 | `198f5ca chore: reserve intrabar price port with null implementation` |
| Commit 2 | `ed2df2a docs: amend ADR-0010 with deferral of faster notification` |
| Files | `application/outcome_ports.py`, `data/intrabar_feed.py` (new) |
| Tests | `tests/unit/data/test_intrabar_feed.py` (new, 3) |
| Gate | default 2043 passed; ruff, format, `mypy domain` pass |
| Behaviour | none; the outcome watch still uses closed candles |

`IntrabarPriceFeed` is runtime-checkable, so a future feed implementation can
be verified against the protocol without a new dependency. Open issue 15 is
marked deferred (G5).

## P10 - closure and evidence

| Item | Result |
|---|---|
| Full gate | default 2043 passed; slow 19 passed; coverage 97.17 %; ruff, format, `mypy domain` pass |
| Golden audit | `d17e604f...` (backtest), `8f7173b7...` (signals) unchanged; `a533b2ad...` (v2) recorded once |
| Behavior-change audit | 8 commits, each lists test files |
| Documentation | `docs/architecture.md` (new modules and flows), `README.md` (keys and the paper section), `docs/runbook.md` (paper path, cost profile, feature store, learning gate, notification delay, v2 golden) |
| OpenSpec | seven proposals marked complete, revalidated with `--strict`, archived as `2026-10-30-<id>`; `openspec validate --specs --strict` passes 7/7 |
| Final report | `runs/implementation/final-report.md` (gitignored) |

### Suggested commit list

`docs: archive openspec changes for phased trading work`,
`docs: document the phased implementation in README, architecture and runbook`,
`docs: close phased implementation log`.

### Status

Every acceptance criterion in section 10 has evidence in the final report.
The only open blocker is the learning enablement gate (item 10 of
`docs/operator_pending.md`), which needs artifacts trained on the operator
machine.

## 4.0.7 - correlation-aware portfolio risk (2026-11-06)

Implements the owner implementation brief of 2026-11-06 on `main`. One
commit, one concern; the documentation pass of 4.1.0 follows it.

### Environment

| Item | Value |
|---|---|
| Branch | `main` |
| HEAD at start | `0dbc0cade06bebba0298c6d31421924adecdb6de` (`release: 6.0.5`) |
| Python | 3.13.17 |
| Working tree at start | not empty (unrelated: modified `docs/remediation/learning-review-2026-10-29.md`, untracked `PROFILE_IMPLEMENTATION_REPORT.md`); both preserved and never staged |

### Commit

| Hash | Subject | Test files touched |
|---|---|---|
| `a4f9136` | `4.0.7: [behavior-change] correlation-aware portfolio risk (default off)` | none: the brief forbade writing or running tests, so the change is validated by the default gate of the previous green HEAD plus ad-hoc checks against synthetic frames and a stub provider |

Staged paths: `domain/portfolio_risk.py`, `analysis/portfolio_covariance.py`,
`trading/portfolio_risk_service.py`, `config/settings.py`,
`common/exceptions.py`, `trading/portfolio.py`,
`strategy/signal_ranking.py`, `services/trading_service.py`,
`app/telegram_bot.py`.

### Scope

- `domain/portfolio_risk.py`: pure math, stdlib only, frozen dataclass inputs.
- `analysis/portfolio_covariance.py`: the only new numpy/scikit-learn consumer;
  the existing `fetch_ohlcv_data` path, inner join, no zero fill,
  Ledoit-Wolf covariance, `PortfolioRiskUnavailable` below two symbols.
- `trading/portfolio_risk_service.py`: config with bounds validation, cycle and
  daily memoization, signed-weight conversion, entry check.
- `strategy/signal_ranking.py`: `select_diversified` added,
  `rank_signals` unchanged.
- `services/trading_service.py` and `app/telegram_bot.py`: wiring, shadow
  logging, daily view build before `/paper`.

### Behavior audit

- `portfolio_risk_mode = "off"` (the shipped default): `size_signal_for`
  returns the pre-change value and the ranking order equals `rank_signals`.
- `shadow`: the original decision is returned and
  `portfolio_risk_shadow` is logged.
- `enforce`: the size is multiplied by `k` or replaced by
  `(0.0, "portfolio:<check>")`; no position is closed.
- `app_version` left at `6.0.5`; no golden baseline re-recorded; no
  `shadow`/`enforce` value written to any tracked file.

### Local validation (not the repository gate, which the brief forbade running)

Import checks on every touched module plus ad-hoc runs against a stub provider
and synthetic frames confirmed: a finite symmetric covariance with a positive
diagonal; the overlap rule excluding a symbol and reporting it; the identical
pair merging into one cluster at threshold 0.7 while uncorrelated pairs stay
apart; HRP weights non-negative and summing to one; the greedy selection putting
an uncorrelated candidate ahead of a same-direction `rho ~ 1` candidate with a
higher base score; mode `off` and `shadow` returning the original size; and
`enforce` refusing with `portfolio:corr_unavailable` when no view is built.

### OpenSpec

Not run for this change: the brief implemented sections 2 to 8 directly and
forbade the OpenSpec, ADR and documentation steps at that stage. The ADR and
the documentation pass are the `4.1.0` commits described below.

## 4.1.0 - documentation alignment and release label (2026-11-06)

### Changes

| File | Change |
|---|---|
| `docs/adr/ADR-0014-portfolio-correlation-risk.md` | new: decisions, consequences, rollout, exit criteria |
| `docs/architecture.md` | layering paragraph and the portfolio risk flow section |
| `docs/runbook.md` | section 19: config reference, rollout, log events, limitations |
| `README.md` | layer map, config key table, portfolio risk section, risk model paragraph |
| `CLAUDE.md` | layer map, repository map, runtime flow |
| `CHANGELOG.md` | `[4.1.0]` entry; `app_version` stays `6.0.5` |
| `docs/open_issues.md` | new section: shadow soak, Prometheus gap, precedent for async callers, CVaR assumption, universe restriction, mark price |
| `docs/implementation-log.md` | this section |

Two numbering lines exist and are recorded on purpose: `app_version` in
`ConfigManager.DEFAULT_CONFIG` stays `6.0.5` (the code version), while the
git tag series carries the release labels (`v4.0.7` for the feature,
`v4.1.0` for this release).

### Status

Documentation matches the current code. The portfolio risk mode is `off`,
the shadow soak is an operator step, and no behavior changed in this pass.

## Integration remediation (2026-12-09, G1–G13)

Owner instruction executed on `main` without stopping for confirmation.
Decisions and findings F1–F5: `docs/adr/ADR-0015-single-sizing-and-candidate-path.md`.
Baseline (`00920ae`): 29 failed / 2403 passed / 5 skipped / 19 deselected;
golden hashes held unchanged after every step.

| Step | Commit | Result |
|---|---|---|
| G1 reproduction tests (xfail) | `ab3650c` | 11 xfailed, observed defects |
| G2 unified sizing | `356a3e0`, docs `b122296` | parity equal, equity 1150 |
| G3 enforce/shadow/off coverage | `32fe8e9` | Q-03 closed |
| G4 ranking marks | `cafe37b` | Q-06 partial |
| G5 `/paper` selection | `d401c8e` | shared `_select_candidates` |
| G6 shadow sizing evidence | `2968b26` | one event per candidate |
| G7 view cache per key | `ab56c00` | 2 builds alternating, max 4 |
| G8 SQLite WAL/timeout/schema | `4d4135d` | wal, 30000, DDL once |
| G9 dead code | `f985df7`, `52349dd`, `9a1719e` | guards green |
| G10 version numbering | `621b9ea` | `app_version` stays `6.0.5` |
| G11 exceptions audit | `b5e57f1` | 218 sites regenerated |
| G12 ADR and status docs | this entry | ADR-0015 accepted |

Tests added: `test_sizing_parity.py`, `test_paper_selection.py`,
`test_paper_ledger_connection.py`, `test_portfolio_risk_cache.py`,
`test_size_signal_async.py`, `test_portfolio_ranking_valuation.py`, plus
dead-code guards in `test_dead_code_guard.py`. No branch was created, no
commit was rewritten, and nothing was pushed.

## Integration remediation 2026-12-10 (second pass, R-01 to R-20)

Final owner instruction executed on `main` without stopping. Base
`9e70357` (instructed `6bb460a` plus one `copyfile/copy.py` commit);
B0 gate 2441 passed / 5 skipped / 19 deselected; golden hashes recorded
before any change (`signals_baseline.json` starts `5fb62233`). Decisions
and per-issue evidence: ADR-0016 and the second-pass table in
`docs/open_issues.md`.

| Issue | Commit | Result |
|---|---|---|
| R-03 profile guard tests | `01b6868` | empty-`chat_data` pending + confirm-before-apply guards |
| R-08 Decimal step rounding | `b80f876` [behavior-change] | risk/leverage `ROUND_DOWN`, stop/target `ROUND_HALF_UP` |
| R-07 event-veto fail-closed | `795e87a` [behavior-change] | enforce lookup failure blocks all candidates |
| R-15 CVaR monotonicity xfail | `16b658d` | category C, owner decision |
| R-05 CPCV tests | `b06bcc1` | counts, partitions, purge/embargo |
| R-05 validation stats tests | `84ceb4f` | DSR/PBO manual values and boundaries |
| R-05 regime HMM tests | `94e758f` | two-cluster fit, filter, unknown flag |
| R-05 execution model tests | `80d5a50` | book walk, impact, funding manual values |
| R-05 meta-label tests | `0988efd` | calibration, Brier, reliability bins |
| R-05 event schema tests | `a6a6520` | valid/invalid payloads, veto thresholds |
| R-05 portfolio risk tests | `89b1acb` | correlation, HRP, solve_scale bindings |
| R-09 lock documentation | `5f3dc26` | Linux-only lock workflow in README |
| R-10 determinism history reset | `e268ea7` | reset clears the configured `indicator_history_path`, not only `runs/`; goldens byte-identical |
| R-12 ADR/counts/docs | this entry | ADR-0016, open-issues table, gate counts |

R-01 (11 `strict=True` sites, lengths guaranteed), R-02 (`e359289` AST
equivalent), R-04 (recorder rounding only, max deviation 4.787e-07),
R-06 (`OhlcvStore` already WAL + busy timeout; concurrency repro clean),
R-11 (parity test already present and divergence-sensitive) and R-13/R-14
(report-only) changed no code. R-16 to R-20 are category C. No branch,
tag, amend, rebase, reset, push or `--no-verify` was used; every commit
staged only its own issue's files.

## Integration remediation 2026-12-11 (third pass, S0 to S18)

Final owner instruction executed on `main` without stopping. Base
`15e5cdf`; bundle `yuj-pre-v3.bundle`; golden hashes equal to the
second-pass B0 at S0 and at every gate. Decisions: ADR-0017 (CVaR guard
plus appendices for S1/S2/S5/S6/S7/S14). Owner actions:
`docs/operator_pending.md` sections 13–18.

| Step | Commit | Result |
|---|---|---|
| S1 determinism isolation | `c874920` | tests no longer delete/write configured runtime paths; two slow runs with unchanged real-file metadata (20 passed) |
| S2 shadow raise limit | `90536cb` [behavior-change] | event-veto read failures raise only in enforce |
| S2 Decimal boundary tests | `c2b0c9e` | 1.1999→1.2, 1.2999→1.3, zero/negative/non-numeric cases |
| S3 ignore working reports | `269001d` | both files gitignored (untracked, untouched); rotation pending owner |
| S4 CVaR feasibility guard | `3e6562d` [behavior-change] | shrink-only post-bisection guard; 0/42 golden sizes changed; xfail removed |
| S5 outside-universe reason | `b91c8ba` [behavior-change] | `portfolio:symbol_outside_universe` in enforce, warning-only shadow |
| S6 portfolio metrics | `b3d2f45` [behavior-change] | decisions/view-build counters gated on `metrics_enabled` |
| S7 shared connection | `e74d4cf` (docs) | attempted and reverted uncommitted: non-daemon aiosqlite threads block process exit; G-23 stays accepted |
| S8 decorrelation design | `8f16471` | documented: scoring-path only, ML path unchanged |
| S9 Q-06 decision | `f70bd05` | last-close valuation recorded as accepted design |
| S10 requirements sync test | `e5a641b` | direct pins match lock; every lock pin hashed |
| S11 compose file | `117f077` | `podman compose config` exit 0; no-secrets test |
| S12 rollout plan | `ebed5f7` | default-off activation order, no default changed |
| S13 intrabar proposal | `d022e73` | OpenSpec proposal awaiting owner approval; no runtime code |
| S14 exchange verification | `f2dde6c` | sandbox expectations set from pinned ccxt; secret vectors confirmed with ccxt; I-03 proposal doc |
| S15 ADR checklists | `67a569d` | acceptance checklists for ADR-0011..0014; statuses unchanged |
| S16 ADR-0017/docs/counts | this entry | third-pass table above; counts updated to the final gate |

S0 changed no code (base discrepancy `9e70357` touching only
`copyfile/copy.py` recorded in the third-pass table). No branch, tag,
amend, rebase, reset, push or `--no-verify` was used.

## Capability completion 2026-12-12 (A1)

| Step | Commit | Result |
|---|---|---|
| A1 PBO correction | 1eeaf9d | `_blocks` row samples + ascending midrank; dominant case 1.0→0.0; seeded reference equality; last-block rows now matter |

Baseline S0: HEAD `545fce4`, golden sha256 recorded in evidence
`S0.md`, default gate 2538 passed / 5 skipped / 20 deselected /
0 xfailed, domain coverage 93.53%. No push or tag in this run.

| Step | Commit | Result |
|---|---|---|
| A2 trial registry v2 + study_statistics | cda8ced | objective/series_kind columns with legacy migration; WF series recorded; domain `study_statistics` single-sourced (optimizer + validate_study delegate); disjoint windows verified |
| A3 CPCV full paths | 8625391 | `cpcv_full_paths` (phi paths, each a full permutation); CPCV objective = median path Sharpe recorded as `cpcv_median_path`; `cpcv_report` benchmark only when inputs are provided |
| A4 validation gate (default off) | 3e19743 | optional `validation_stats` gate on `evaluate_promotion` (off/shadow/enforce, fail-closed); new default-off config keys; ADR-0018 |
| B1 single funding term in v3 | 2dca7af | fees/slippage helper split; v2 bit-identical (200 seeded exact-equality cases); v3 buy 0.2 / sell −0.2 / disabled 0.0 on the reproduction profile |
| B2 paper v3 funding parity | 289eda1 | paper close uses `ExecutionCostV3.funding_fraction` when configured; simulator/paper parity within 1e-12 buy and sell; legacy path unchanged |
| C1 HMM history filter window | c564416 | `regime_filter_window` (default 200, min 2); resolve filters the window and takes the last state; heuristic unchanged |
| C2 persisted standardization stats | 7532b3f | `observation_mean/deviation` on params + sidecar; artifacts without them fail safe (retrain); resolve uses stored stats |
| C3 entry-time HMM state | 369fcc6 | `TradingSignal.hmm_state` → tracker details → ledger `hmm_state_source` (`entry`/`legacy`, old rows `resolution`); calibration uses entry rows only |
| C4 artifact cache with refresh | 1f46bf1 | `common/artifact_cache.py` (fingerprint + None-refresh semantics); regime params/multipliers and meta models cached through it; `artifact_refresh_seconds=300` |
| D1 meta sizing consistency | b6830d3 | `size_signal` primes meta-label; enforce without probability returns `meta:unavailable`; shadow/off unchanged |
| D2 meta feature-set contract | 30b60f8 | `store_feature_set_hash` (base features) written to payload+metadata; missing features raise; store lookup filtered by hash; training picks largest hash group; hash-less artifacts unusable |
| D3 startup dependency checks | 03f5c7b | meta without feature store exits 2 at startup; event-veto/regime dependency warnings once; off never refused |
| D4 bounded meta probability cache | 2ee8d8d | insertion-ordered cache capped at 5000 entries (oldest evicted); `cached_probability` unchanged |
| E1 prompt escaping for news | ad25043 | `_render_batch` XML-escapes id/published/title (incl. quotes), strips control characters, truncates titles to 500 chars |
| E2 timezone-safe veto window | 5dbe3c3 | stored `published_at` normalized to UTC; veto compares via `julianday` (verified against target SQLite) |
| E3 thread-safe LLM budget | f2b7c1f | hourly call slot reserved under a lock before the request; token usage added under the same lock; 50-thread test caps at the hourly limit |
| E4 scheduled event extraction | abb2b35 | shared `extract_events_from_news` (script delegates, exits unchanged); `_event_extraction_loop` default-off behind both enable keys, scheduler-store job `event_extraction` |

Remediation pass over the remaining-defects report (base `a397c34`;
`CHANGELOG.md` Unreleased verified present in the committed tree;
A1–H1 each exactly one commit in `git log`):

| Step | Commit | Result |
|---|---|---|
| R0 CPCV warning | 3a3a5d7 | runbook §22 + ADR-0018 warn CPCV unreliable until fix (superseded by R1) |
| R1 CPCV leakage fix | 44ea10a | chronological prefix history + block-wise previous closes in `_default_validation_series`; dummy-model recording tests (int + datetime indexes) failed on old code; real-XGBoost feature check: future rows in frame change 78/101 last-row features; walk-forward inputs pinned unchanged |
| R2 lower median | 9d8c7cd | `cpcv_median_path_index` = lower median `S_(ceil(phi/2))`, lowest attaining index; `cpcv_report` and optimizer use it; odd phi unchanged; ADR-0018/runbook amended (owner decision) |
| R3 invalid_splits reason | 45fd325 | explicit split validation in `study_statistics` (`invalid_splits` vs indivisible `length_mismatch`); ADR-0018 enum amended |
| R4 gate startup refusal | 34660ac | `validation_gate_mode=enforce` exits 2 at startup, `shadow` warns once (no consumer exists); thresholds unconfirmed/unused (owner decision) |

Verification in the committed tree (2026-12-13): default gate
2636 passed / 5 skipped / 20 deselected (the 33 tests that failed
in the review bundle for missing fixtures pass here); domain
coverage 94.09% (2013 statements, 119 missed, gate 90%); ruff check
and format clean; `mypy domain` clean; golden JSON files unchanged
by R1–R4. Slow suite run twice: 19 passed, 1 failed — the signals
byte-compare differs in 2 fields (~1e-15) and fails identically at
base `a397c34` in this environment (open_issues R5).

## Integration and completion run v2 2026-12-14

Executed on `main` by the v2 brief; run file
`docs/remediation/integration-run-2026-12-14.md`. Steps are recorded
there with gate counts; SHAs are collected in S15.

- 2026-12-14 S0 baseline and premise verification: files
  `docs/remediation/integration-run-2026-12-14.md` (created, premise
  table P1–P10) and this log; no tests added and no production
  change. Gates: 2674 passed / 5 skipped / 20 deselected, domain
  coverage 94.16%, ruff check/format clean, `mypy domain` clean,
  slow 20 passed twice, golden hashes equal to the S0 baseline.
  Foreign file `docs/remediation/learning-review-2026-10-29.md`
  recorded (1 file, 1+/1-) and left untouched.
- 2026-12-14 S1 documentation reconciliation: files `CLAUDE.md`,
  `README.md`, `docs/open_issues.md`, plus this log and the run file;
  no tests added. Test counts updated to the S0 measured
  2674 passed / 5 skipped / 20 deselected; live-execution and
  encryption-variable status reconciled with the code; named paths
  existence-checked (evidence list). Gates before commit: default
  suite plus coverage, ruff, mypy, golden (see run file).
- 2026-12-14 S2 legacy encryption variable detection: files
  `utils/security.py`, `tests/unit/utils/test_security.py` (3 tests
  added), `docs/runbook.md`, `docs/open_issues.md`, plus this log and
  the run file. Behavior: legacy-only password logs one error naming
  both variables and returns None. Gates before commit: see run file.
- 2026-12-14 S3 salt safety: files `common/exceptions.py`,
  `utils/security.py`, `config/settings.py`, `main.py`,
  `tests/unit/utils/test_security.py` (4 tests added),
  `tests/unit/test_main_startup.py` (1 test added),
  `docs/adr/ADR-0016-second-pass-remediation.md`,
  `docs/runbook.md`, plus this log and the run file. Behavior:
  missing salt with encrypted material is refused (flag + startup
  exit 2); no material keeps create-as-before. Gates: see run file.
- 2026-12-14 S4 event veto startup warnings and extraction loop tests:
  files `main.py`, `tests/unit/test_main_startup.py` (3 tests added,
  1 updated), `tests/unit/analysis/test_event_extraction_scheduled.py`
  (4 tests added, real SchedulerStore), `docs/runbook.md`,
  `docs/open_issues.md`, plus this log and the run file. Gates: see
  run file (full gate green after commit 1; see run file for final).
- 2026-12-14 C0 handover verification (continuation brief): files
  the run file (S0-S4 statuses corrected to COMMITTED, owner
  push recorded, handover differences logged) plus this log; no
  tests run for this documentation correction. S5 uncommitted work
  was saved to evidence (`S5-wip.patch` and a copy of the untracked
  S5 test file) before any change. Push range
  `a397c34..22a2d5d` verified with no foreign or secret-like path.
- 2026-12-14 INC-1 audit (audit only, no test runs): the previous S5
  fail-before run executed real training (9753.28s, invalid evidence
  per continuation rule 1.9). Inventory of `artifacts/`, `runs/`,
  `logs/` (1030 files, 347 in the incident window) and 40 artifact
  pointers (25 xgboost pointers changed) classifies INC-1 as
  POINTER_CHANGED, urgent owner decision OD-INC1-B; old pointer
  values unknown, nothing restored or deleted. Details in the run
  file INC-1 section.
- 2026-12-14 S5-A script-test guard: file
  `tests/unit/scripts/conftest.py` plus run-file/log updates. Script
  unit tests now raise on any real training, promotion against a
  repository-root registry, or network fetch; tmp_path registries
  still work. Targeted folder run: 77 passed, only the four saved
  S5 WIP tests failed (awaiting S5-B/C); full gates run at S5
  completion.
- 2026-12-14 S5 validation gate inputs in training promotion: files
  `scripts/train_models.py`, `main.py`,
  `tests/unit/scripts/test_train_validation_gate.py` (5 tests),
  `tests/unit/modeling/test_promotion.py` (2 tests),
  `tests/unit/test_main_startup.py` (messages updated), ADR-0018 and
  the runbook validation section, plus this log and the run file.
  Behavior: shadow wired with `validation_stats=None` (outcome
  unchanged, decision gains `validation_gate`); unknown/enforce exit
  2 before setup. Gates: see run file.
- 2026-12-14 S3F salt-refusal ordering: files `main.py`,
  `tests/unit/test_main_startup.py` (1 test added), plus this log
  and the run file. The salt check now runs before stack creation
  in `run()`; existing cleanup tests pass unchanged. Gates: see
  run file.
- 2026-12-14 S6 trial producer: BLOCKED, no code change. A tracked
  production scan for `HyperparameterOptimizer(` found no caller
  (evidence `S6-grep.txt`); the entrypoint needs an owner decision.
- 2026-12-14 S7 validate_study empty-study test: file
  `tests/unit/scripts/test_validate_study.py` (1 test added, passes
  immediately; no production change). Gates: see run file.
- 2026-12-14 S8 exchange live-path guards: file
  `tests/unit/trading/test_exchange_live_path_guards.py` (4 tests,
  fake gateway records every call, tmp ledger only; no production
  change — no gap found). Gates: see run file.
- 2026-12-14 S9 artifact rejection coverage and retraining runbook:
  files `tests/unit/strategy/test_regime_model.py` and
  `tests/unit/modeling/test_meta_model_contract.py` (2 rejection
  cases added; the basic missing-stats/store-hash cases already
  existed), `docs/runbook.md` (legacy regime/meta-label retraining
  procedure, operator action), plus this log and the run file.
  Gates: see run file.
- 2026-12-14 S10 OHLCV cache deduplication: BLOCKED, no code
  change. The unified cache key and the PK-upserting OHLCV store
  already deduplicate (archived cache-store change); evidence in
  the run file S10 note.
- 2026-12-14 S12 intrabar seam and proposals: Part A BLOCKED
  (existing `add-intrabar-outcome-feed` proposal recorded awaiting
  owner approval; openspec CLI absent so no validation), Part B
  `tests/unit/data/test_intrabar_feed.py` additions (null-feed
  parametrized cases plus a no-production-reference guard; the
  pre-existing protocol tests retained), Part C BLOCKED (deferred
  proposals not scaffolded, CLI absent; open_issues items 6, 8, 14
  marked awaiting owner approval). Gates: see run file.
- 2026-12-14 S13 golden hash drift verdict: documentation only.
  The `golden.sha256` signals entry (`8f7173b7...`) does not match
  the computed file hash (`5fb62233...`); the backtest entry
  matches; neither file was edited. Details in the run file.
- 2026-12-14 S14 owner/operator register sync: file
  `docs/operator_pending.md` (section 20 added, A4 bullet updated),
  plus this log and the run file. Every 1.6 item and v2 BLOCKED row
  now appears exactly once; no decision changed.
- 2026-12-14 S15 final gates and closing record: all gates green
  (2717 passed, coverage 94.20%, slow 20 passed twice, golden
  unchanged); run file completed with SHAs, changed texts, BLOCKED
  list, and owner list. Push `22a2d5d..97b56b7` verified with
  `git ls-remote` equal to local HEAD at verification time.
- 2026-12-15 v3 A1 register corrections: files
  `docs/operator_pending.md` (OD-INC1-C, OD-PUSH-REC, OD-F7 added to
  section 20), `docs/remediation/integration-run-2026-12-14.md`
  (ohlcv.db fact cross-referenced, S15 row APPROVED with closing
  commit f3a7f9f), the v3 run file (created), plus this log. Docs
  only; no decision changed.
- 2026-12-15 v3 A2 guard hardening: files
  `tests/unit/scripts/conftest.py` (pass-through removed,
  `allow_tmp_promotion` opt-in fixture),
  `tests/unit/scripts/test_guard_promote.py` (1 test),
  `tests/unit/scripts/test_train_models_lifecycle.py` and
  `tests/unit/scripts/test_train_validation_gate.py` (promotion
  tests now request the opt-in), plus this log and the run file.
  Gates: see run file.
- 2026-12-15 v3 B1 presentation run-table repair: file
  `docs/remediation/presentation-upgrade-2026-12-14.md` (duplicate
  placeholder rows removed, S6 SHA filled, S7 marked PENDING).
- 2026-12-14 S11 per-candle duration for 1M coverage: files
  `domain/performance.py`, `domain/outcome.py`,
  `application/performance_report.py`, `services/trading_service.py`,
  3 new test files (8 tests), 2 worked-example coverage pins
  updated, `docs/runbook.md`, `docs/open_issues.md` (item 11
  resolved), plus this log and the run file. Behavior: 1M coverage
  uses actual month lengths from timestamps; constant unchanged.
  Gates: see run file.
- 2026-12-14 presentation S0 baseline and snapshots: files
  `tests/unit/app/test_presentation_snapshots.py` (8 tests) and the
  presentation run file (created). Gates: 2644 passed, coverage
  94.09%, golden unchanged.
- 2026-12-14 presentation S1 contract document: files
  `docs/presentation-style.md` (created, frozen from S0), `CLAUDE.md`
  (one-line pointer), `docs/open_issues.md` (D6 noted entry). Gates:
  2644 passed, coverage 94.09%.
- 2026-12-14 presentation S2 shared formatting helpers: files
  `domain/presentation.py`, `tests/unit/domain/test_presentation.py`
  (17 tests), `app/telegram_bot.py`, `application/outcome_message.py`
  (byte-identical routing). Gates: 2661 passed, coverage 94.16%,
  `domain/presentation.py` 100%.
- 2026-12-14 presentation S3 escaping contract: files
  `tests/unit/app/test_presentation_contract.py` (4 tests),
  `app/telegram_bot.py` (Trend/Condition code-span escaping fix,
  [behavior-change]). Gates: 2665 passed, coverage 94.16%.
- 2026-12-14 presentation S4 emoji and language contract: file
  `tests/unit/app/test_presentation_emoji.py` (4 tests, no violation
  found). Gates: 2669 passed, coverage 94.16%.
- 2026-12-14 presentation S5 style gate parity: file
  `tests/unit/scripts/test_style_pins.py` (2 tests; ruff pins already
  agreed, no config change). Gates: 2671 passed, coverage 94.16%.
- 2026-12-14 presentation S6 documentation style: files
  `docs/open_issues.md` (4 mojibake em-dashes fixed),
  `tests/unit/scripts/test_doc_style.py` (3 tests),
  `docs/presentation-style.md` (documentation conventions). Gates:
  2674 passed, coverage 94.16%.
- 2026-12-15 v3 B3 contract-to-code alignment: recomputed emoji
  (45) and box-drawing (3) sets from production string literals;
  both match `docs/presentation-style.md` exactly and the precision
  table is unchanged (snapshot tests green). No document change.
- 2026-12-15 v3 B4 presentation closing gates: full gates green
  (2718 passed, slow twice, golden unchanged) and presentation S7
  marked APPROVED in its run file. Inventory: only the known
  pre-existing `runs/` suite writes and log appends; `artifacts/`
  unchanged.
- 2026-12-15 v3 C0 governance mode: WAIVED (`openspec` CLI absent,
  no documented install command); OD-VAL-WAIVER recorded in the v3
  run file and `docs/operator_pending.md` section 20.
- 2026-12-15 v3 C3 /models command: files `app/telegram_bot.py`
  (`/models` handler, registered), `tests/unit/app/test_telegram_models_command.py`
  (6 tests), `README.md`, `docs/runbook.md` (section 26). Read-only;
  no artifact directory is created by the adapter's read methods.
- 2026-12-15 v3 C1 telegram proposals: 8 proposal directories under
  `openspec/changes/` (enablers, models, outcomes, digest,
  validation, events, source-health alert, weekly report), each
  with proposal, tasks (waiver line), and a spec delta with five
  scenarios; enablers also carries a design.md. Docs only.
- 2026-12-15 v3 C2 telegram enablers: files
  `app/telegram_paging.py`, `domain/telegram_read_models.py`,
  `application/telegram_read_ports.py`,
  `services/telegram_read_adapters.py`, `app/bot_i18n.py`,
  `app/telegram_bot.py` (optional ports), `main.py` (existing
  construction site wiring), `docs/presentation-style.md` (D6
  language rule), tests for paging (6), adapters (6), and bot
  strings (4). Gates: see run file.
- 2026-12-15 v3 C4 /outcomes command: files `strategy/signal_tracker.py`
  (`recent_resolutions` pure read), `app/telegram_bot.py` (`/outcomes`),
  `tests/unit/strategy/test_signal_tracker_read.py` (3 tests),
  `tests/unit/app/test_telegram_outcomes_command.py` (6 tests),
  `README.md`, `docs/runbook.md`.
- 2026-12-15 v3 C5 /digest command: files `app/telegram_bot.py`
  (digest counts/text helpers extracted, scheduled path byte-identical,
  `/digest` handler registered), `tests/unit/app/test_telegram_digest_command.py`
  (4 tests), `README.md`, `docs/runbook.md`.
- 2026-12-15 v3 C6 /validation command: files
  `backtesting/trial_registry.py` (read-only `latest_study_summary`),
  `app/telegram_bot.py` (`/validation`),
  `tests/unit/backtesting/test_trial_registry_latest.py` (3 tests),
  `tests/unit/app/test_telegram_validation_command.py` (5 tests),
  `README.md`, `docs/runbook.md`.
- 2026-12-15 v3 C7 /events command: files `trading/event_veto.py`
  (read-only `recent_events`), `app/telegram_bot.py` (`/events`),
  `tests/unit/trading/test_event_veto_recent.py` (3 tests),
  `tests/unit/app/test_telegram_events_command.py` (6 tests),
  `README.md`, `docs/runbook.md`.
- 2026-12-15 v3 C8 source-health alert evaluation: files
  `application/source_health_alerts.py`, `config/settings.py` and
  `config/profile_schema.py` (both keys default-off/30),
  `app/profile_i18n.py` (labels/help), `tests/unit/application/test_source_health_alerts.py`
  (4 tests), `docs/runbook.md`, `docs/operator_pending.md`
  (OD-SCHED-C8C9). Wiring BLOCKED: no existing periodic source-health
  loop; creating one is owner-only.
- 2026-12-15 v3 C9 weekly report evaluation: files
  `application/weekly_report.py`, `config/settings.py` and
  `config/profile_schema.py` (`weekly_report_enabled`, default
  false), `app/profile_i18n.py` (labels/help),
  `tests/unit/application/test_weekly_report.py` (3 tests),
  `docs/runbook.md`. Sending wired BLOCKED as OD-SCHED-C8C9.
- 2026-12-15 SD L1 Linux gates: container from the repository
  Dockerfile (copy of HEAD with .git mounted, git installed in the
  ephemeral container) — 2791 passed, coverage 94.28%, slow passed,
  golden equal, hermetic diff empty. One test-isolation fix landed
  first (signal-generator gate warehouse path).
- 2026-12-15 SD F1/F2 final gates and record: Windows gates green
  (2791 passed, slow twice, golden equal, hermetic inventory clean);
  run file completed with the D1-D16 decision table and runtime log.
  F3 BLOCKED (origin precondition failed; no push attempted).
- 2026-12-15 SD R10 register corrections: section 20 now carries
  OD-POL-TEST, OD-RT-STORES(-REPLACED), OD-FOREIGN, OD-S6, OD-S10,
  and OD-S13 (each once, with evidence); v3 run-file E2 SHA filled.
- 2026-12-15 SD R9 owner acceptances: ADR-0016 status completed
  with fail-closed note; register records OD-VAL-WAIVER (accepted
  with conditions, validate by 2026-12-31), D6-LANG accepted as
  implemented, OD-F7 keep aggregate, OD-F9 rejected, OD-SCHED-C8C9
  stay unwired/default-off.
- 2026-12-15 SD R8 latest-study error logging: files
  `backtesting/trial_registry.py` (query errors logged at WARNING,
  missing file/table still silent `None`),
  `tests/unit/backtesting/test_trial_registry_latest.py` (1 test).
- 2026-12-15 SD R7 golden manifest: signals line updated to the
  current file hash per the declared-change rule (last manifest
  refresh at `945ce7a`; intentional re-record at `a280527`). No
  golden JSON changed.
- 2026-12-15 SD R6 OHLCV limit slicing: files `data/data_provider.py`
  (cached/stored returns sliced to the requested limit),
  `tests/unit/data/test_ohlcv_limit_slicing.py` (2 tests),
  `docs/open_issues.md` (item 5 resolved).
- 2026-12-15 v3 C10 F7 decision: docs only. `/portfolio` already
  shows the open-position count in its aggregate snapshot (no
  per-position lines); no new command created. OD-F7 kept open in
  the register.
- 2026-12-15 standard-decisions H0 handover and backups: runtime
  backup taken under evidence `rt-backup/20261215T043644Z` (full
  artifacts tree, store files, manifest); origin discrepancy
  recorded (origin at `2612f3d`, not `97b56b7`); no bot process.
  Run file `docs/remediation/standard-decisions-run-2026-12-15.md`
  created.
- 2026-12-15 SD P1 test isolation: call-time default paths in 9
  production modules (refactor), hermetic fixtures + write guard in
  `tests/conftest.py` with `tests/support/runtime_guard.py`, and
  isolation fixes in the holdout-guard, standalone-scripts, and
  signal-generator tests (tmp outputs/cwd/warehouse path). First
  full run flagged exactly those three tests; all pass targeted now.
- 2026-12-15 v3 C11 docs and register: files `README.md` (command
  prose and 2777 counts), `CLAUDE.md` (counts and layer-map rows for
  the new modules), plus this log and the run file. Runbook section
  26 and operator register section 20 already carried the new
  commands, flags, OD-VAL-WAIVER, and OD-SCHED-C8C9.
- 2026-12-15 SD R1 runtime stores: profile_history unchanged (50
  entries); indicator_history: 2 signature rows deleted (144 -> 142),
  0 replaced. Backup `rt-backup/20261215T043644Z` intact.
- 2026-12-15 SD R2 quarantine mechanism and pointer decisions:
  `modeling/artifacts.py` honors `runs/quarantine.json` (absent: no
  effect; malformed: fail-closed), 27 pointers restored (12
  rewritten), 13 quarantined, verified 40/40 read-only. No version
  directory deleted; no bot restart. Correction (2026-12-23,
  remediation S1/S9): that verification covered `ArtifactRegistry`
  pointers only; `ModelManager` could still load legacy `models/`
  files for quarantined keys until S1 blocked the fallback, after
  which all 13 keys resolve untrained despite legacy files present.
- 2026-12-15 SD R4 learning-review output path: default output moved
  from the tracked remediation document to
  `runs/learning-review-latest.md`; the tracked document is a
  historical artifact and was not touched by this step (its
  pre-existing dirty state is unchanged).
- 2026-12-15 SD R5 trial-study CLI: files `scripts/run_trial_study.py`,
  `tests/unit/scripts/test_run_trial_study.py` (5 tests),
  `docs/runbook.md`. Default objective is empty (exit 2, no write);
  injection is the seam. The CLI was not run against any registry.
- 2026-12-15 v3 E1/E2 final gates and record: all gates green
  (2777 passed, slow twice, golden unchanged, presentation S7 SHA
  filled from B4); v3 run file completed with SHAs, changed texts,
  BLOCKED list (C8/C9 wiring OD-SCHED-C8C9), and owner list. No push.
- 2026-12-22 remediation run S0-S2: S0 preflight (HEAD `abccb4b`, backup
  and hash inventory outside the repo, baseline 2791 passed); S1 legacy
  quarantine bypass blocked in `ModelManager.get_model` plus public
  `ArtifactRegistry.is_quarantined` and a meta-label cache guard (2805
  passed); S2 quarantine lifecycle in registry/manager/learner/train
  script plus verified atomic `scripts/release_quarantine.py`, runbook
  3.2, README and ADR-0008 addendum (2817 passed).
- 2026-12-22 remediation run S3-S5: test isolation extended to
  `models/` (defaults redirected to `tmp_path`, guard covers `models/`;
  2820 passed); S4 push audit recorded undetermined (reflog pushes
  2026-12-15 09:20/11:19 during the previous run window, no local hook or
  config mechanism); S5 default trial objective from stored candles in a
  temporary artifact root (2826 passed).
- 2026-12-23 remediation run S6-S9: source-health alerts and weekly
  report wired into the existing scheduled loop, default off, quiet-hours
  and profile aware, weekly ISO-week state persisted under `runs/`
  (2838 passed); OpenSpec: all 10 changes validate `--strict` via the
  npx cache, waiver lines removed (S8); docs sync closing OD-INC1-C on
  R3 evidence, correcting OD-PUSH-REC and the R2 40/40 claim, and
  updating test counts to 2838 passed (S9). Run file:
  `docs/remediation/remaining-issues-run.md`. No push.
