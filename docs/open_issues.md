# Open Issues Register

Status as of 2026-12-25 (remediation S0-S10 delivered in v4.4.1; operational
validation in progress; fourteen-day paper soak not yet accepted).
A `blocked` entry never guesses missing content; it records the reason and moves on.
Resolved items live under Resolved with their evidence; nothing resolved stays
in the open lists.

## Remediation run 2026-12-22/23 - resolved

Evidence: `docs/remediation/remaining-issues-run.md` (steps S0-S10).

- [x] Quarantine bypass in `ModelManager.get_model`: quarantined keys,
  unreadable quarantine files, and registry versions without a current
  pointer no longer fall back to legacy `models/` files; the model returns
  untrained and cached trained models are evicted once blocked. All 13
  quarantined keys (every one with legacy model+scaler files present)
  resolve untrained after the fix (S1). The earlier R2 "40/40 verified"
  claim covered registry pointers only.
- [x] Quarantine lifecycle: promotion raises for quarantined keys, training
  stores versions without promoting or caching them, train script and
  learner report quarantined/promotion_failed, and
  `scripts/release_quarantine.py` releases one key only after metadata and
  hash verification with atomic pointer and quarantine updates (S2).
- [x] Test isolation covers `models/`: model-path defaults redirect to
  `tmp_path` and the runtime write guard snapshots `models/` per test (S3).
- [x] Trial-study CLI has a real default objective from stored candles in a
  temporary artifact root; insufficient data exits 2 writing nothing (S5).
- [x] Source-health alerts and the weekly report are wired into the
  existing scheduled loop, default off, quiet-hours and profile aware,
  weekly state persisted under `runs/` (S6, S7).
- [x] OpenSpec: all 10 active changes validate `--strict`; waiver lines
  removed ahead of the 2026-12-31 deadline (S8).

Still open from this run (owner actions, not code): authorize any push
(push actor for 2026-12-15 is undetermined, S4), live activation, key
rotation. Quarantined-key state as of 2026-12-25: 12 of the original 13
keys were released after verification (Phase 3); the bot has been
restarted and loads them trained. `xgboost:BTC/USDT:1d` stays
quarantined (`rmse_degraded`, candidate `20261225T013216383809Z` RMSE
`2775.08` to `3595.33` vs max ratio `1.25`) per owner decision on
2026-12-25 (keep quarantined, no training). See
`docs/operator_pending.md` section 20 (`OD-INC1-B`) for versions and
evidence.

## Operational validation 2026-12-25

- [ ] Earlier paper soak window started 2026-12-25T18:51:43Z is VOID
  (session U00, 2026-12-28): the bot was not running at consolidation
  (manifest PIDs 18868 and 27212 absent), the daily comparison recorded
  no evidence on 2026-12-25..27 and exited 3 (missing
  `C:\ME\yujtrade-venv-313` path) on 2026-12-28, the scheduled task
  `YujTradeSoakDailyCompare` is disabled, and runtime data was backed up
  with a verified SHA-256 manifest. This window counts for nothing; a
  fresh 14-day soak starts in U12.
- [x] Source-health monitor wiring and accuracy: `MarketDataProvider`
  creates `SourceHealthMonitor` and records real fetch outcomes; `/health`
  reports `Sources: X/Y healthy (U untested)` where never-probed sources
  count as untested (not healthy), and `SourceHealthAdapter` passes
  `healthy`/`degraded`/`untested` to alerts without false recovery or
  degradation transitions from `untested`. Verified against the real
  `TradingService` via `create_trading_stack()` with no stubs for
  `portfolio_snapshot` or `market_data_provider` (`Health OK`, `Equity:
  10000`, `Open: 0`; earlier `Portfolio: n/a`/tracebacks came from
  stubbed probes with non-callable `portfolio_snapshot`). Alert defaults
  (`source_health_alerts_enabled=false`) unchanged; local soak flags
  `performance_ledger_enabled=true` and `enable_scheduled_analysis=true`
  are set only at soak start (`model_learning.enabled=false`).
- [x] Single-use Phase 4 holdout (BTC/USDT `1d` from stored candles) —
  RUN ONCE on 2026-12-25 with `exit 0`, `--confirm`, no `--with-ml`, no
  `--force-rerun`, no tuning and no rerun. CSV
  `C:\ME\holdout-data\BTCUSDT_1d_stored.csv` (1051 real stored rows from
  `runs/ohlcv.db`, `2024-02-09` to `2026-12-25` UTC, 0 gaps/duplicates/nulls,
  SHA-256 `d4135223f1fee74ba2236b31c8f68a827ddf56597994049aa2ddd80db414b3fb`).
  Preflight on first 893 rows only (`nrows=893`, never read last 15% into
  signals, `HoldoutGuard.consume` not called, state file absent then):
  data clean, 35 signals, `rejected={"no_signal": 558, "errors": 0}`.
  Holdout result (`runs/manual/holdout_btc_1d.json`, schema `holdout-v2`,
  158 rows `2026-07-21` to `2026-12-25` UTC, warmup 300, slice hash
  `11677f3c985e11c41b69bb90a4daad0e65a0f6246a402c34f72917d74a5a914d` now
  recorded in `runs/holdout_used.json` with `forced=false`): 19 signals,
  signal `rejected={"no_signal": 139, "errors": 0}`, simulator rejected
  `{"size_zero": 10, "no_window": 1, "no_outcome": 0, "unfilled": 0}`,
  `trades_count=8`, `win_rate=0.25` (25%), `final_equity=1000500.88` vs
  `equity_start=1000000.0`, top-level `sharpe=-0.6318` (`metrics_v2`
  profit factor `0.7442`, sortino `-0.9377`, max drawdown depth `0.05556`)
  and legacy `profit_factor=1.1360`, `sharpe_legacy_pnl=0.1475`,
  top-level `max_drawdown=0.001746`, `buy_and_hold_return=-0.258768`
  (`"return"` field equals `buy_and_hold_return` by design),
  `bootstrap_ci_95=[-15.36, 10.88]`, Monte Carlo mean `-2.73`
  (95% CI `[-15.22, 10.81]`). **ML models were not evaluated**
  (`with_ml=false`). Slice is consumed and will not be rerun.
- [ ] Redis connection to external provider (see `docs/operator_pending.md`
  section 20 `OD-REDIS-CONN`): plain RESP PING times out and TLS handshake
  gets EOF on the configured host/port with `REDIS_SSL=false` — external
  provider/port/TLS or firewall/IP-allowlist issue, not a code defect.
  Bot runs normally without cache; owner must verify endpoint/TLS and
  `.env` (`REDIS_SSL=true` for TLS ports) and IP allowlist, then restart.
- Sections 13 and 14 of `docs/operator_pending.md` remain open and
  deferred to the owner.

## Resolved — verified this session

- [x] Container image verified with Podman: `podman build --format docker`
  succeeds, `scripts/docker_healthcheck.py` exits 0 in-container, the image
  runs as `appuser` with writable `runs artifacts logs reports`.
- [x] TA-Lib on `python:3.13-slim-bookworm`: `TA-Lib==0.8.1` installs from the
  lockfile and imports inside the image.
- [x] Base-image digest pinned: `sha256:a1165e27...5f4d641`, resolved live
  from the registry, not guessed.
- [x] Full-repo lint is zero: `ruff check .` and `ruff format --check .` pass
  (the v3.0 baseline of 948 errors is gone; the last of it fell to the
  Python-3.13 modernization in phase 8). `mypy domain` is clean.
- [x] Golden is hermetic and non-trivial: the determinism test resets
  `runs/indicator_history.db*` before recording, so output no longer depends
  on local warehouse state. 59 signals / 15 trades, byte-stable across runs:
  `signals_baseline.json` `CAC5D8A6...`, `backtest_baseline.json` `833F5643...`.
- [x] `docs/exceptions_audit.md` regenerated: all 159 `except Exception`
  sites re-verified with current line numbers; every handler logs or
  re-raises. Re-verified 2026-12-09 (G11): 218 sites in current production
  code, table regenerated from an AST scan.
- [x] Cache TTL consistency (3 commits, no behavior change): every effective
  TTL asserted by `tests/unit/common/test_cache_ttl_config.py` (23 tests),
  integer-literal `ex=`/`cache_ttl` forbidden by
  `tests/unit/test_cache_ttl_source.py`. Golden hashes unchanged.
- [x] OpenSpec proposal `add-asset-reference-store` validated (`--strict`)
  and committed; implementation awaits approval.
- [x] README test count corrected (321, was "197"); empty local fixture
  stub directories removed.
- [x] v4.0 core: enforced application gates, mandatory verified artifact
  metadata, pickle removal, strategy-level holdout, exit-code-2 startup,
  zero-comment code, CI lint/types/tests/coverage/golden/audit/secrets/docker
  jobs, hash-less-lock documented with the `lock-refresh` workflow.
- [x] v3.0 pre-flight items closed during v3.0/v4.0: junk scripts removed,
  deterministic fixtures, expanded docs/ADRs, walk-forward/holdout and model
  lifecycle tests added, `.gitignore` denylist complete.

## Integration remediation 2026-12-09

Owner instruction of 2026-12-09, executed on `main` in steps G1–G13.
Decisions: `docs/adr/ADR-0015-single-sizing-and-candidate-path.md`.
Baseline before the run (`00920ae`): 29 failed / 2403 passed / 5 skipped /
19 deselected; golden hashes recorded and unchanged after every step. No
new branch, no history rewrite, no push.

| Finding | Status | Commit |
|---|---|---|
| F1 sizing divergence paper vs exchange | fixed | `356a3e0` |
| F2 equity/exposure not at marks | fixed | `356a3e0` |
| F3 `/paper` selection bypassed veto/caps | fixed | `d401c8e` |
| F4 SQLite: no WAL/timeout, DDL per connection | fixed | `4d4135d` |
| F5 single-slot portfolio view cache | fixed | `ab56c00` |
| Enforce/shadow/off sizing coverage (Q-03) | fixed | `32fe8e9` |
| Ranking equity at marks (Q-06, partial) | fixed | `cafe37b` |
| Shadow sizing evidence per cycle (Q-01) | fixed | `2968b26` |
| `app/tasks.py` orphan module | removed | `52349dd` |
| CoinDesk caller-less helpers | removed | `9a1719e` |
| Version numbering clarified, value kept | documented | `621b9ea` |
| Exceptions audit re-verified (218 sites) | documented | `b5e57f1` |

Still open and untouched by this run: the Q-01 14-day shadow soak itself
(operator step), live execution, and every operator/out-of-scope item
listed in the instruction (key rotation, Redis/Binance/CoinDesk hosts,
probe/sandbox, lock refresh, model training).

## Remaining — still true, verified

- [ ] Live execution: the ccxt gateway
  (`trading/exchanges/ccxt_gateway.py`) and the execution service
  (`trading/exchanges/execution_service.py`) exist; submission is
  blocked by `exchange_live_enabled=false` and
  `execution_dry_run=true`; live activation is operator-only
  (`docs/operator_pending.md` section 6).
- [ ] `bulk_download` for higher timeframes needs user approval and execution;
  `mtf_data_missing` rejections on thin data are expected until then.
- [ ] Real-data network training and the 14-day paper soak acceptance
  remain gated: `model_learning.enabled` stays `false` and no network
  training is run. The real-data single-use holdout has been consumed
  once (see above); soak acceptance is decided only after 14 days of
  paper evidence (`docs/soak-checklist.md`).
- [ ] `LONG_TERM_CONFIG` thresholds and indicator formulas stay frozen.
- [x] Hash-pinned `requirements.lock` — **resolved 2026-12-09**: generated
  in a Linux Podman container (`python:3.13-slim-bookworm`, the repo
  Dockerfile base) with the lock-refresh workflow's command plus
  `--allow-unsafe` (pins pip/setuptools/wheel, without which
  `--require-hashes` rejects the file). Verified by installing the lock
  into a fresh container with `--require-hashes` (ccxt 4.5.90 imports).
  The Dockerfile now installs from the lock with `--require-hashes`, and
  `lock-refresh.yml` uses the same `--allow-unsafe` flag.
- [ ] Proposal `add-asset-reference-store` is unapproved: sections 3.2-3.7 of
  the cache directive must not be implemented until approved.
- [x] `config.json` contradiction resolved: untracked in `98bcc57`
  (file removed from the index, stays on disk, `.gitignore:194` intact).
  Golden independence is proven by
  `tests/unit/common/test_config_json_independence.py` (defaults identical
  with and without the legacy override) and untracked status is enforced by
  `tests/unit/scripts/test_dead_code_guard.py::test_config_json_stays_untracked`.
- [x] `aiosqlite==0.22.1` is pinned in `requirements.lock` and imported by
  the async stores; the "declared but unpinned" entry was stale.
- [x] Naive `datetime.now()` replaced with timezone-aware
  `datetime.now(UTC)` in `app/telegram_bot.py:397`.
- [x] `backtrader` removed from `requirements.txt` (never imported by any
  tracked production module); enforced by
  `tests/unit/scripts/test_dead_code_guard.py::test_backtrader_neither_declared_nor_imported`.
- [x] Phase 1 (architecture & I/O): `PaperLedger` migrated to `aiosqlite`
  with the append-only and unique-`signal_id` contract preserved; run-scoped
  external-data memoization collapses one upstream call per datum per cycle.
  Update 2026-12-09 (G8): `PaperLedger`/`SchedulerStore` use WAL, a 30 s busy
  timeout and once-per-instance schema setup.
- [x] Phase 2 (signal quality & observability): `signal_history.json` is
  TTL-bounded and rotates, `AdaptiveThresholdManager` state survives a
  restart, replayed cycles are idempotent, and every lifecycle transition
  carries correlation IDs and metrics.
- [x] Phase 3 (model lifecycle): feature-drift detection
  (`modeling/drift.py`), warm-start retraining, guarded promotion with
  automatic rollback (`modeling/promotion.py`), a training CLI with
  `--dry-run`/`--warm-start`/`--data`, a versioned Monte-Carlo block in the
  holdout report, a walk-forward validation job, and a prediction-time
  feature trace. Rationale in `docs/adr/ADR-0008-model-lifecycle.md`.
- [x] Training corrupted the promoted artifact. A model resolves its file
  paths from its own `model_path`, and `ModelManager.get_model` points that
  path at the promoted artifact directory so the model can be loaded from it.
  `fit()` then saved the new weights *into the promoted version directory*,
  invalidating its recorded `files_sha256` and making the promoted artifact
  fail `verify_current` on the next load. Training now writes to a staging
  directory and the registry copies the staged files into the new version; a
  non-promoted candidate is also evicted from the in-memory cache so the next
  prediction reloads the promoted artifact. Enforced by
  `tests/unit/modeling/test_training_isolation.py` (7 tests).
- [x] Golden baselines were not byte-reproducible on every machine: the
  determinism test failed on a clean checkout with ULP-level drift in
  `confidence_score` only. **Resolved 2026-12-09**: the recorder now rounds
  `confidence_score` to 6 decimals, which makes the generated bytes
  identical on Windows and on the Linux image (verified in a Podman
  `python:3.13-slim-bookworm` container built from the repo Dockerfile:
  64 signals, only 12 confidence values differed before rounding, max
  relative diff 5.3e-15; backtest baselines were already identical). The
  baseline was re-recorded with the rounded recorder and the determinism
  suite passes on both platforms. The hash check stays the gate.

## New issues for the next phase — in fix order

1. ~~Remove dead `scripts/run_golden.py` and `scripts/install_mock.py`.~~
   **Resolved (verified 2026-12-09)**: neither file is tracked any more;
   `tests/unit/scripts/test_dead_code_guard.py` keeps them gone.
2. ~~Remove tracked junk `symtemp.txt`.~~ **Resolved (verified
   2026-12-09)**: not tracked any more, guarded by the same dead-code test.
3. ~~Fix the stale `BacktestingEngine` claim in
   `tests/unit/strategy/test_signal_tracker.py`.~~ **Resolved (verified
   2026-12-09)**: no `BacktestingEngine` reference remains in that file.
4. ~~Remove or wire the four caller-less fetcher methods
   (`get_exchange_info`, `get_all_futures_symbols`, `get_circulating_supply`,
   `get_all_assets`).~~ **Resolved (verified 2026-12-09)**: all four are
   gone from production code and listed in `REMOVED_METHODS`. Update
   (G9c): the two caller-less CoinDesk helpers (`get_latest_news`,
   `get_bitcoin_price_index`) were removed the same way. If exchange
   filters are wanted, that needs its own proposal first.
5. ~~Deduplicate OHLCV caching.~~ **Resolved** (archived cache-store
   change unified the entry; standard-decisions R6 sliced cached/stored
   returns to the requested limit so a warm entry serves smaller requests
   without refetching). Tests: `test_ohlcv_limit_slicing`.
6. Memoize run-level static fetches: without Redis,
   `get_fundamental_data`/`get_onchain_data` hit the network once per
   symbol per timeframe (5x per run). Cache per analysis cycle, not per
   call. Changes fetch timing, so propose before implementing.
   Awaiting owner approval (proposal `add-run-level-fetch-memo`; not
   scaffolded at integration run v2 S12 because the openspec CLI is
   absent on that host).
7. ~~Sync `sqlite3` in async paths (`SchedulerStore`,
   `IndicatorHistoryWarehouse`, `PaperLedger`).~~ **Resolved**: all three
   stores are on `aiosqlite` (see IMPROVEMENT_REPORT.md Phase 1). Update
   2026-12-09 (G8): `PaperLedger` and `SchedulerStore` additionally use
   WAL, a 30 s busy timeout and once-per-instance schema setup; per-call
   connections remain (G-23, accepted).
8. Feature store for training reuse. The Phase 3 prediction trace records
   what the model saw at prediction time; a store that training can consume
   needs its own OpenSpec proposal (`add-feature-store`) before it is built.
   Awaiting owner approval (proposal `add-feature-store-training-reuse`;
   not scaffolded at integration run v2 S12 because the openspec CLI is
   absent on that host).
9. **Documented as a limitation, 2026-10-29** (`835e677`). Signals the
   tracker resolved with the pre-phase-3 logic are not part of the report.
   Backfilling them would need the non-reproducible current-price fallback,
   so they stay excluded and are not backfilled. The report states the
   exclusion in `legacy_resolutions_note` and counts it in the `coverage`
   block (decision G8).
10. ~~Performance report — data provider windowing.~~ **Resolved 2026-10-29**
    (`870d0c4`). `MarketDataProvider.fetch_ohlcv_range` pages the candles by
    time window, and `_resolve_signal_outcome` fetches the expiry window
    directly instead of deriving a count. A signal reconciled later than its
    expiry no longer fails the coverage check because of the request size.
11. ~~Performance report — the `1M` candle duration is a fixed 43200
    minutes.~~ **Resolved 2026-12-14** (integration run v2 S11). The
    fixed constant is unchanged for other uses, but the `1M` coverage
    input now derives per-candle durations from the candle timestamps
    themselves (`domain.performance.durations_from_timestamps`, last
    candle reusing the previous duration, fixed fallback below two
    timestamps); the report coverage block carries `duration_source`.
    Tests: `test_monthly_durations`, `test_monthly_coverage_resolution`,
    `test_performance_duration_source`.
12. ~~Sharpe in `scripts/run_holdout.py` is a different quantity.~~ **Resolved 2026-10-29**
    (`447b8bf`). The report is `holdout-v2`: the top-level `sharpe` is the
    unified annualised value from `domain/performance.py`, and the previous
    quantity is kept as `sharpe_legacy_pnl`. The single-use holdout protocol
    is unchanged.
13. **Documented as a decision, 2026-10-29** (`835e677`). The report
    equity curve stays a model, not the paper portfolio: it compounds fixed
    fractions of the signal model and carries
    `equity_source: "signal_model"`. The executed paper portfolio is a
    second, labelled view (`build_portfolio_summary`,
    `equity_source: "paper_portfolio"`) that agrees with the report on the
    same outcomes within `1e-9`. Merging them would change the meaning of
    the reported equity, so they stay separate (decision G7).
14. The reported cost model is flat per trade: no partial fill, no funding
    cost, no maker/taker distinction and no slippage model beyond the
    constant rate. The paper engine uses the same two rates, so the report
    and the paper engine agree on the cost, but neither models the fill.
    Awaiting owner approval (proposal `add-paper-cost-model-fills`; not
    scaffolded at integration run v2 S12 because the openspec CLI is
    absent on that host).
15. **Deferred 2026-10-29** (`198f5ca`, decision G5). The outcome
    notification is only raised on a closed candle, so the delay is the candle
    duration plus the watch interval. The intrabar seam is reserved
    (`application/outcome_ports.py:IntrabarPriceFeed`,
    `data/intrabar_feed.py:NullIntrabarPriceFeed`) and nothing is wired: the
    data provider offers no intrabar stream. See
    `docs/adr/ADR-0010-signal-outcome-notifications.md`.
16. ~~`app/tasks.py` and the `TaskServiceContainer` build a second stack and
    a second `SignalTracker` over the same `signal_history.json`.~~
    **Resolved 2026-12-09 (G9b)**: the orphaned module and its tests are
    deleted; `tests/unit/scripts/test_dead_code_guard.py` now guards against
    any production import of `app.tasks` and against the file returning.
17. ~~The outcome watch fetches the candles with a count, not a time range.~~
    **Resolved 2026-10-29** (`870d0c4`). `_watch_group` calls
    `fetch_ohlcv_range(symbol, timeframe, oldest, now)`, so a signal observed
    long after its creation still finds the window it needs.

## Legacy tracked artifacts (resolved in v3.0, still true)

- `models/` untracked via `git rm --cached` (files stay on disk);
  `/models/` is gitignored. No default-marker test and no `ModelManager`
  predict path depends on it.
- `calibration.json` was never tracked; gitignored, stays untracked.
- `*.db` under `runs/` are runtime-only, untracked and ignored.

## Out of scope (user-side)

- [ ] Move `ENCRYPTION_PASSWORD` to `SECRET_ENCRYPTION_PASSWORD` env var (user):
  code detects the legacy name; operator migrates.
- [ ] Physical reshuffle into `infrastructure/` (future work).
- [ ] Organization secret manager adoption (future work).
- [ ] Live execution enablement (future work, requires `execution_dry_run` review).
- [x] `docker-compose.yml` is present at the repository root (added in S11,
  commit `117f077`, `podman compose config` exit 0); the earlier "stays
  absent" note is superseded.

## app.log remediation 2026-10-22 - resolved

Evidence: `docs/remediation/app-log-2026-10-22.md`. Baseline tag
`pre-applog-remediation`.

- [x] E01 CryptoPanic `auth_token` printed in plain text: redacted by a loguru
  patcher in `config/logger.py`. `113b299`.
- [x] E16 Full Cloudflare HTML logged: error bodies are tag-stripped and capped
  at 200 characters. `6cb8261`.
- [x] E14 (config part) `diagnose=True` would print locals: file sink options
  moved to `FILE_SINK_OPTIONS` with `diagnose=False`. `e85e7ff`.
- [x] E04 `database is locked`: WAL, 30 s busy timeout, per-instance lock in
  `IndicatorHistoryWarehouse`. Reproduced at 200 concurrent tasks before the
  fix. `6bf4842`.
- [x] E02 CoinGecko 10011: endpoint and credential now selected by
  `coingecko_api_tier`. `a7ba02b`.
- [x] E03 CoinGecko circuit breaker: consequence of E02, no separate change.
- [x] E05, E07, E12 Upstream timeouts and 403s now raise
  `UpstreamUnavailableError` and count toward the breaker. `00a67f0`.
- [x] E08 DeFiLlama `Protocol not found`: `/v2/chains` verified live (HTTP 200,
  421 chains). `1daec0c`.
- [x] E11 `Source coindesk failed` for unsupported symbols: CoinDesk is only
  added for BTC and ETH. `cf3f3cf`.
- [x] E10 CoinDesk not-found swallowed at DEBUG: now a WARNING with status and
  body. `facfd17`.
- [x] E09 `api.coindesk.com` DNS failures: CoinDesk news gated behind
  `coindesk_news_enabled`, default off. Host confirmed non-resolving. `df5eb2e`.
- [x] E14 tracebacks absent: 49 `exc_info` sites converted to
  `logger.opt(exception=...)`, and the file sink format now includes
  `{exception}`. `0a896be`, `1803d52`.
- [x] E15 Analysis failure without symbol or timeframe: `analyze_symbol` now
  logs both and re-raises. `ee16a14`.

## app.log remediation 2026-10-22 - open

- [ ] U1 Rotate the CryptoPanic key. It was printed in `logs/app.log`. Rotate at
  the provider, re-encrypt with `python scripts/encrypt_keys.py`, and delete old
  log copies. User-side.
- [ ] U2 Redis host. `getaddrinfo failed` (code 11001) means the configured host
  does not resolve. Copy the current host and password from the Redis Cloud
  dashboard into `.env`. User-side.
- [ ] U3 Binance futures reachability. `fapi.binance.com` timed out for every
  symbol while spot succeeded. Test from the runtime machine; if it fails,
  derivatives data is unavailable on this network. User-side.
- [ ] U5 CoinDesk host. `api.coindesk.com` does not resolve (verified
  2026-10-23). CoinDesk news stays disabled until it does.
- [ ] U6 CryptoPanic access. Cloudflare returned 403 for every request. Confirm
  the provider account allows API access from this network.
- [ ] E06 Messari 404s: BLOCKED, not fixed. On 2026-10-23 `data.messari.io`
  returned 404 for the API root and for every candidate slug including
  `bitcoin`, so the ticker-to-slug theory could not be verified and no mapping
  was written. Needs confirmation that a Messari plan is active and what the
  current base URL is.
- [ ] `messari_asset_slugs` config key is declared but unpopulated, pending E06.
- [ ] CoinDesk OHLCV endpoint (`spot/v1/historical/ohlcv`) could not be verified
  because the host does not resolve. Path and parameters are unchanged and
  unverified.
- [x] `get_latest_news` and `get_bitcoin_price_index` in
  `data/sources/coindesk_fetcher.py` were unreferenced by runtime code.
  **Resolved 2026-12-09 (G9c)**: both methods removed; their names are in
  `REMOVED_METHODS` so the dead-code guard keeps them gone.
- [x] `PaperLedger` and `SchedulerStore` — **resolved 2026-12-09 (G8)**:
  both now connect with a 30 s timeout, set `journal_mode=WAL` and
  `busy_timeout=30000`, and run their schema DDL once per instance behind a
  lock (`tests/unit/trading/test_paper_ledger_connection.py`). They still
  open a connection per call (G-23, accepted limitation), but the DDL is no
  longer repeated on every connection.

## Post-run verification 2026-10-23 - resolved

- [x] Binance futures breaker no longer blocks spot: separate
  `futures_circuit_breaker`. `a03cc85`.
- [x] Tracebacks start on their own line in the file sink. `dd076f0`.
- [x] CoinDesk OHLCV endpoint corrected to `spot/v1/historical/{days|hours}`,
  verified live with HTTP 200 and real candles for BTC 1h and ETH 1d. `5050bce`.
- [x] `decorrelation_disabled` logged at DEBUG; the warehouse was verified
  healthy (45,794 rows). `f0a5091`.
- [x] Messari gated behind `messari_enabled` (default off). `34f999c`.

## Post-run verification 2026-10-23 - open

- [ ] E06 Messari: root cause is now known and is not a code bug.
  `api.messari.io/metrics/v1` returns HTTP 401 "A Messari Enterprise membership
  is required" with the configured key. `data.messari.io/api/v1` is retired
  (404). To restore on-chain metrics, an Enterprise plan is required; then set
  `messari_enabled` to true and update `base_url` to
  `https://api.messari.io/metrics/v1`. The ticker-to-slug mapping was never the
  problem and no slug map is needed for the metrics path.
- [ ] `messari_asset_slugs` config key remains declared but unused; it may be
  removable once the Messari path is settled.
- [ ] CoinDesk `hours` endpoint returned HTTP 429 (rate limit exceeded) during
  probing while `days` succeeded. The 1h path works through the same endpoint
  family but the account tier may cap hourly history. Watch for 429 on
  `historical/hours` in the next run.
- [x] `modeling/models.py` constructed `FeatureEngineer()` without a history
  provider. **Resolved 2026-12-09**: `BaseModel` now accepts optional
  `config_manager`/`history_provider` and defaults to an
  `IndicatorHistoryWarehouse` at `indicator_history_path` (same wiring as
  `SignalGenerator`); `ModelManager` forwards its config manager.
  Covered by `tests/unit/modeling/test_models_history_provider.py`. Note:
  the ML feature path still consumes raw indicator columns via
  `create_features`; decorrelation weights remain a scoring-path concept,
  now with history available on both sides.
  **Reconfirmed 2026-12-11 (third pass S8)**: `create_features` call sites
  are `modeling/models.py:231,356,516,664`,
  `modeling/model_manager.py:269,557` and `modeling/optimization.py:170`,
  all fed by a `FeatureEngineer` built with the shared
  `history_provider` (`modeling/models.py:44,53,57,58,173,180,475,483`);
  decorrelation weights are applied only in scoring
  (`strategy/signal_generator.py:142` via
  `features/feature_engineering.py:189-190` ->
  `analysis/correlation.py:48`). `docs/architecture.md` does not require
  decorrelation on the ML path, so no code changed: applying scoring
  weights inside `create_features` would change model inputs and require
  retraining every artifact. If that is ever wanted, it needs its own
  proposal with a default-off switch and a retraining plan.

## app.log remediation 2026-10-24 - resolved

Evidence: `docs/remediation/app-log-2026-10-24.md`.

- [x] 17 of 98 indicators could never return a value: talib/pandas_ta results
  indexed with `[-1]` after being handed a Series, single-output results treated
  as DataFrames, multi-column long/short frames rejected by a row-wide NaN
  guard, `dpo` forward-shifted, and `rmi`/`tii`/`vw_rsi` calling functions that
  pandas_ta 0.4.71b0 does not expose. `2ad7773`.
- [x] `CircuitBreakerError` is now an `UpstreamUnavailableError` and the breaker
  announces its transitions once, so an open breaker no longer produces a
  traceback per rejected call. `c8186f7`.
- [x] `RateLimiter` no longer sleeps while holding its lock, so a saturated
  endpoint cannot freeze its siblings. `354b8a0`.
- [x] Enrichment handlers and the news aggregator report an unreachable source
  once per outage instead of once per symbol. `ada137d`.
- [x] `ResourceManager` attempts a failed Redis connection once instead of on
  every call. `c8186f7`.

## app.log remediation 2026-10-24 - open

- [x] Golden baselines re-recorded (2026-12-09): see the resolved
  byte-reproducibility item above. The current baseline holds 64 signals
  and 16 trades; with confidence rounded to 6 decimals it reproduces
  byte-identically on Windows and in the Linux image.
- [ ] `get_macro_economic_data` is reached from both the `macro` and
  `market_indices` memo scopes, so one analysis cycle issues two sets of five
  AlphaVantage requests against a 5/minute budget. Collapsing them changes fetch
  timing and needs a proposal (see open issue 6).
- [ ] `fapi.binance.com` and `api.coingecko.com` do not resolve on this network.
  Still user-side (U3); the code now degrades without per-symbol error spam.


## Rate limit, candle cache and continuous learning 2026-10-25 - resolved

- [x] Rate limits are configured per provider and shared through
  `common/rate_limit.py`; `MarketIndicesFetcher` no longer bypasses the
  CoinGecko budget, and a 429 parks the provider for its `Retry-After`.
  `9576e7c`.
- [x] Candles are stored as one canonical series per symbol/timeframe in
  `runs/ohlcv.db`, so a Redis outage no longer forces a refetch and the cache
  key no longer embeds the requested limit (closes open issue 5 for the
  analysis path). `99d8bb1`.
- [x] The Redis OHLCV payload wrote epoch seconds while the reader parsed
  milliseconds, so every hit returned 1970 dates and was refetched. `99d8bb1`.
- [x] Per-symbol continuous learning runs after each cycle, warm-starts from
  the promoted artifact and promotes only through `evaluate_promotion`.
  `model_auto_train_on_predict` stays false. `f015340`.

## Rate limit, candle cache and continuous learning 2026-10-25 - open

- [ ] `model_learning.enabled` defaults to false. Enable it in `config.json`
  after reviewing the first artifacts in `artifacts/`.
- [ ] The learner fetches its data through `get_data_for_model`, which caps the
  window with `model_data_limits`; a longer history for drift detection would
  need a separate limit.
- [ ] `OhlcvStore` keeps one SQLite connection per provider instance. A
  multi-process deployment would need WAL-aware coordination.
- [x] `get_macro_economic_data` is still reached from both the `macro` and
  `market_indices` memo scopes; the AlphaVantage limiter now caps the damage at
  one provider-wide budget, but the duplicate fetch remains. Resolved
  2026-10-26: the indices path no longer fetches macro at all and the two
  implementations collapsed into one. `a0a3a1d`.

## app.log 2026-10-26 remediation - resolved

- [x] Redis could not be reached at all: the host did not resolve and the scheme
  was hardcoded to `rediss://`. `REDIS_URL`, `REDIS_USERNAME` and `REDIS_SSL`
  are now configurable and `.env` points at the live endpoint with
  `REDIS_SSL=false`. `bed47d0`.
- [x] One analysis cycle issued sixteen AlphaVantage requests against a
  five-per-minute budget, from two duplicate implementations and a per-symbol
  fan-out, which is why the logged run never finished. One implementation, five
  series, single-flight, and task-based cycle memoisation. `a0a3a1d`. This
  closes the duplicate-fetch item recorded on 2026-10-25.
- [x] `aiohttp.ServerDisconnectedError` and peers escaped as raw exceptions and
  were logged at ERROR by every enrichment handler. All transport failures now
  map to `UpstreamUnavailableError`; `report_fetch_failure` is one function.
  `de3648e`.
- [x] With the cache finally enabled, the 50-connection pool exceeded the
  server's client limit and redis-py raised instead of waiting. The pool is
  bounded and blocking, and `ResilientRedis` turns cache failures into misses.
  `4efcff0`.

## app.log 2026-10-26 remediation - open

- [ ] No model is trained for the configured symbol/timeframe pairs, so every
  cycle logs `model_unavailable` for lstm and xgboost and the ML score
  contributes nothing. Run `scripts/train_models.py` and review the artifacts.
- [ ] `fapi.binance.com` and `api.coingecko.com` remain unreachable from this
  network (U3, U4); `cryptopanic.com` returns a Cloudflare 403 (U6). The code
  degrades quietly, but futures context, CoinGecko fundamentals and news are
  absent until the network allows them.
- [ ] The Redis endpoint is ~200 ms away, so a cache read costs a fifth of a
  second. `REDIS_MAX_CONNECTIONS` and `REDIS_POOL_TIMEOUT` are the knobs if the
  pool saturates again; a closer region would be the real fix.
- [ ] `logs/app.log` is appended to by every pytest run, which makes the file
  hard to read as evidence. Consider a separate log file for tests.


## Exchange connectivity 2026-10-29 - open

Items resolved with the safe default of ADR-0011 and ADR-0012. Each one is a
blocked decision, not a silent assumption.

- [x] ~~`TradingService.execute_signal` and
  `TradingService.portfolio_snapshot` are absent from
  `services/trading_service.py`.~~ **Obsolete, closed 2026-12-09**: both
  methods exist (see also G-11) and `/paper` executes through them;
  `execute_signal` now sizes through the shared async `size_signal` path
  (ADR-0015 D-c). Recorded here so the stale claim is not re-opened.
- [ ] `lbank2` does not exist in `ccxt==4.5.90`; the `lbank` class reports
  `version == "v2"` and is used instead. Recorded in ADR-0011.
- [ ] The LBank permission endpoint is `supplement/api_Restrictions`, not
  `v2/supplement/api_Restrictions.do`. Its response fields were not verified
  against official LBank documentation, so `verify_key_permissions` returns
  `(False, "lbank_rule_not_defined")` and LBank cannot reach live.
- [ ] `kucoin` refuses `set_sandbox_mode(True)` in `ccxt==4.5.90`
  (`TypeError: 'NoneType' object is not iterable`). The registry keeps
  `sandbox_expected` true; the gateway reports `sandbox_not_supported` and
  the venue stays unreachable until ccxt fixes it or a sandbox host is
  documented.
- [ ] Official Ourbit API documentation could not be located from this
  environment. `docs/exchange_ourbit_api.md` is a template and the gateway is
  not implemented; `factory.build_gateway` raises `OurbitNotReady`.
- [x] `requirements.lock` generated and verified 2026-12-09 (see the
  Remaining section); `requirements.txt` remains pinned to `ccxt==4.5.90`
  and the lock carries its hashes.
- [ ] `coinbase` and `bullish` remain `secret_encoding == "base64"`
  because a real key was never inspected. Switch to `plain` if the key is
  single-line.
- [ ] Venue sandbox support is unverified for every venue whose
  `sandbox_expected` is `None`. `scripts/probe_exchanges.py` records it;
  the field is updated in the registry in its own commit afterwards.


## Exchange connectivity review 2026-10-29 - open

Findings from `yujtrade_exchange_connectivity_review.md`. Each one is tracked
until the remediation run closes it or states why it stays open.

- [x] G-01 (fixed in R3) live ledger is built without `initialize()`; every ledger call
  raises `no such table` on a fresh database and `/exchange_halt` does not
  work. Remediated in R3; see `docs/remediation/exchange-remediation-2026-10-29.md`.
- [x] G-02 (fixed in R5) `reconcile_once` has no production caller, so a `pending_submit`
  or `submitted` row is never resolved and `unknown` is never detected.
  Remediated in R5.
- [x] G-03 (fixed in R8) the live confirmation flow is not wired: `issue_confirmation` has no
  caller and the code never reaches `submit_signal`. Remediated in R8.
- [x] G-04 (fixed in R6) `/exchange_execute` calls `portfolio.equity(entry, stop)` with two
  arguments, so sizing fails and every order is refused with
  `invalid_quantity`. Remediated in R6.
- [x] G-05 (fixed in R4) the 32-character client order id exceeds the Gate limit of 28 and the
  Kraken `userref` receives a symbol fragment. Remediated in R4.
- [x] G-06 (fixed in R9) the shadow soak cannot be measured: no reference price, no stored
  refusals. Remediated in R9.
- [x] G-07 (fixed in R8) the confirmation code is consumed before the risk checks. Remediated
  in R8.
- [x] G-08 (fixed in R10) the key permission verdict is not cached and runs in sandbox and
  shadow. Remediated in R10.
- [x] G-09 (fixed in R4) reconciliation only looks orders up by `clientOrderId`. Remediated
  in R4.
- [x] G-10 `mypy domain` failed with the pinned mypy because `domain` had no
  `__init__.py`. Closed upstream before this run; `mypy domain` is clean.
- [x] G-11 `TradingService.execute_signal` and `portfolio_snapshot` were
  missing. Closed upstream before this run.
- [x] G-12 (fixed in R11) kucoin declares `sandbox_expected=True` but ccxt 4.5.90 cannot
  enable it. Remediated in R11.
- [ ] G-13 `secret_encoding` for coinbase and bullish is still `base64`
  without a real key check. Operator step: inspect a key and switch to
  `plain` in the registry if it is single-line.
- [x] G-14 (fixed in R1) ADR-0011 and ADR-0012 were recorded as accepted without a written
  operator confirmation. Remediated in R1; both are `proposed` until the
  operator confirms in writing.
- [x] G-15 (fixed in R1) the OpenSpec proposal was marked approved without confirmation.
  Remediated in R1.
- [x] G-16 (fixed in R13) the run report overstates phases 6, 7, 8 and 10. Remediated in R13.
- [x] G-17 (fixed in R12) `review_is_accepted` resolves `docs/adr` from the working
  directory. Remediated in R12.
- [x] G-18 (fixed in R6) the sizing error is swallowed at debug level. Remediated in R6.
- [x] G-19 (fixed in R12) `_enable_sandbox` maps `AttributeError` to a sandbox error.
  Remediated in R12.
- [x] G-20 (fixed in R12) dead helpers. Remediated in R12.
- [x] G-21 (fixed in R5) `exchange_reconcile_interval_seconds` is configured but unused.
  Remediated in R5.
- [x] G-22 (fixed in R12) `scripts/seed_exchange_env_names.py` is outside the playbook.
  Remediated in R12.
- [x] G-23 every ledger method opens a new connection. Accepted limitation, no
  change planned. (2026-12-09, G8: `PaperLedger` and `SchedulerStore` no
  longer repeat their schema DDL per connection, and both use WAL with a
  30 s busy timeout; the per-call connection itself is unchanged.)
  **Attempted and reverted 2026-12-11 (third pass S7)**: a shared
  long-lived connection per instance passed its new concurrency/close
  tests (26 passed in 1.93 s) but the test process then failed to exit:
  aiosqlite worker threads are non-daemon, so every instance that is
  never explicitly closed (the common case in tests and scripts) keeps
  the interpreter alive after its event loop closes. Per the S7 rule
  the change was reverted uncommitted; G-23 stays accepted with the
  per-call connection model. Revisit only with an owned lifecycle
  (every construction site closes, verified by a process-exit test).
- [ ] G-24 halt does not cancel open orders. By design; documented in R13.
- [ ] G-25 LBank never reaches live because the permission rule is undefined.
  By design; documented in R13.
- [ ] G-26 Ourbit stays blocked until official API documentation exists. By
  design; documented in R13.

## Exchange remediation 2026-10-29 - open

- [x] G-27 clock-dependent test fixture: the signal tracker fixtures used fixed
  dates (2026-10-01), so `_prune_expired` (ttl 30 days) deleted the rows once "now"
  passed 2026-10-31. The tests failed regardless of isolation. Fixed in the v4 run
  (P1) by making the fixtures relative to `datetime.now(UTC)`. The earlier label
  (test isolation) was wrong.


## Exchange remediation summary 2026-10-29

| Finding | Status |
|---|---|
| G-01, G-02, G-03, G-04, G-05, G-06, G-07, G-08, G-09 | fixed |
| G-10, G-11 | already fixed upstream before this run |
| G-12, G-14, G-15, G-16, G-17, G-18, G-19, G-20, G-21, G-22 | fixed |
| G-13, G-23, G-24, G-25, G-26 | open by design or operator item |
| G-27 | fixed in v4 (clock-dependent fixture) |

Commit hashes are listed per phase in
`docs/remediation/exchange-remediation-2026-10-29.md`.

## Portfolio correlation risk 2026-11-06 - open

Implemented under the owner implementation brief of 2026-11-06
(`a4f9136`, release label `4.0.7`; this documentation pass records the
`4.1.0` label). The mode ships `off`, so `6.0.5` behavior and the golden
baselines are byte-identical. Decisions: ADR-0014.

- [ ] Q-01 (P2) The shadow soak is not done. `portfolio_risk_mode` must run in
  `shadow` for at least 14 daily cycles and the `portfolio_risk_shadow`
  records reviewed before `enforce` is set. Exit criteria recorded in
  `docs/runbook.md` section 19.3 and ADR-0014: view built in more than 98% of
  cycles, rejection rate 5-40% of candidates, no single check rejecting more
  than 80%, no non-finite output. Operator step. The sizing evidence is now
  collected automatically: in `shadow` mode `_select_candidates` sizes every
  selected candidate each cycle, so no manual `/exchange_execute` run is
  needed to gather `portfolio_risk_shadow` records.
- [x] Q-02 (P3) Prometheus series for the portfolio checks are not emitted.
  `common/metrics.py` was not modified by the implementation brief's explicit
  path list, so the only evidence is the structured log
  (`portfolio_risk_shadow`, `portfolio_risk_reject`,
  `portfolio_view_unavailable`). A follow-up can add the rejection counter,
  the scale histogram, the volatility and cluster gauges and the view-build
  duration to the existing pattern.
  **Resolved 2026-12-11 (third pass S6)**: `yujtrade_portfolio_decisions_total{decision}`
  (`ok|rejected|corr_unavailable|shadow`) and
  `yujtrade_portfolio_view_builds_total{status}` (`ok|unavailable`) are now
  emitted from the sizing and view-build paths, gated on
  `metrics_enabled` (default `false`, so behavior and registry are
  unchanged until enabled). Names documented in `docs/runbook.md` section 7.
- [x] Q-03 (P3) `enforce` needs the risk view to be built before
  `size_signal_for` runs. **Resolved 2026-12-09**: `TradingService.size_signal`
  is async and awaits `ensure_portfolio_risk_view()` itself whenever the mode
  is not `off`, so no caller has to remember it; a failed build surfaces as
  `portfolio:corr_unavailable`. Covered by
  `tests/unit/services/test_size_signal_async.py`
  (`test_enforce_size_signal_builds_view_when_missing`,
  `test_enforce_size_signal_reports_unavailable_view`,
  `test_shadow_size_signal_logs_and_keeps_size`,
  `test_off_size_signal_never_builds_a_view`).
- [x] Q-04 (P3) The CVaR check assumes `cvar95` is nondecreasing in the scale
  factor. It holds for the 5% tail of a linear combination of return series,
  but the bisection result is not proven optimal for every book; the existing
  contract only asserts the cap holds at the returned `k`.
  **Resolved 2026-12-11 (third pass S4, ADR-0017)**: CVaR is not monotonic
  (227/500 seeded samples decrease at some step), but the bisection `low`
  endpoint stays feasible and the impact analysis found 0 infeasible
  returns in 500 samples and 0 changed sizes on 42 golden-derived inputs.
  `_cvar_bisect` now re-checks feasibility after bisection and only shrinks
  by halving (else `0.0`, fail-closed); the `xfail` is replaced by a
  500-sample property test (feasible and never larger than bisection).
- [ ] Q-05 (P3) The covariance is estimated on the symbols of `symbols.txt`.
  A candidate whose symbol is absent from the list, or whose overlap fell
  below `portfolio_corr_min_overlap_days`, is refused with
  `portfolio:corr_unavailable` in enforce, although `RiskManager` could size
  it. A per-symbol fallback (for example treating the candidate as its own
  cluster with its own volatility) would need its own proposal.
  **Decision recorded 2026-12-11 (third pass S5)**: the refusal stays
  conservative; only its reason changed. A symbol absent from the built
  view now refuses in enforce with `portfolio:symbol_outside_universe`
  (and a warning log in shadow, where the decision is unchanged; `off`
  is unaffected). A view that cannot be built at all still reports
  `portfolio:corr_unavailable`. The per-symbol fallback remains an owner
  decision needing an explicit risk threshold; see
  `docs/operator_pending.md` section 15.
- [x] Q-06 (P3) The book weight uses the last close of the view as the mark
  price for symbols inside the view, not the entry or the current mark.
  **Partially resolved 2026-12-09 (G4)**: `_apply_portfolio_ranking` now
  builds its prices from the view plus the marks of open positions outside
  the view, and the equity handed to `book_weights` comes from those prices
  (covered by `tests/unit/services/test_portfolio_ranking_valuation.py`).
  Still open: whether a view symbol's own reference price should be its
  last close or its current mark — same class of decision as L-05.
  **Design decision recorded 2026-12-11 (third pass S9)**: the reference
  price for valuation is the last close (ADR-0015 decision D-a); the order
  itself still uses the signal entry. No code change. Closed on that
  basis, subject to owner confirmation.
- [x] Q-00 (P3) Layer and behavior guard: `domain/portfolio_risk.py` imports
  only the standard library, `tests/unit/test_architecture.py` passes,
  production code carries no comments or docstrings, and with the mode `off`
  no function changed its observable result.

## Exchange remediation v4 2026-11-02 - open

Source: `yujtrade_exchange_review_v2_open_issues.md`. Full detail and per-phase
gate output are in `docs/remediation/exchange-remediation-v4-2026-11-02.md`.

| Finding | Status | Commit |
|---|---|---|
| H-01 read failure never reaches unknown | fixed | P3 |
| H-02 clock-dependent tracker fixtures | fixed | P1 |
| H-03 boolean config read with `bool()` | fixed | P6 |
| M-01 duplicate signal consumed the code | fixed | P5 |
| M-02 one venue blocked all venues | fixed | P4 |
| M-03 first Redis failure suppressed at low uptime | fixed | P2 |
| M-04 reconcile blocker list grew unbounded | fixed | P4 |
| L-01 request timeout never applied | fixed | P7 |
| L-02 soak report missing unknown criterion | fixed | P8 |
| L-03 docs and reports inaccurate | fixed | P12 |
| L-04 config keys undocumented | fixed | P11 |
| I-01 no operator cancel command | fixed | P10 |
| I-02 halt was global only | fixed | P9 |

Open, blocked by an operator decision or official documentation:

- [ ] I-03 balance and fee reconciliation baseline is undefined. Open decision.
- [ ] I-04 client order id support is unverified for every venue.
- [ ] I-05 LBank permission rule is undefined.
- [ ] I-06 Ourbit endpoints are undocumented.
- [ ] I-07 sandbox expectations and the probe need the operator machine.
- [x] L-05 sizing reference price (entry vs last close) — **resolved
  2026-12-09, decision D-a in ADR-0015**. Valuation (equity and exposure)
  uses the last closed candle of the signal symbol and the marks of open
  positions; the order price, stop and target still come from the signal
  entry. Both the paper and exchange paths size through the one
  `TradingService.size_signal`.
- [ ] L-06 sending an older signal through `/exchange_execute` is an open decision.

## Security audit 2026-11-02

Source: `docs/local/audits/security-audit/security-audit-2026-11-02-yujtrade.md`
(local, gitignored). Tools run: semgrep 1.183.0, bandit 1.9.4, gitleaks
8.30.1, trivy 0.74.0, pip-audit 2.10.1.

| Finding | Severity | Status | Commit |
|---|---|---|---|
| S-01 Actions pinned to mutable tags | P2 | fixed | `c548e8e` |
| S-02 No workflow `permissions:` block | P2 | fixed | `c548e8e` |
| S-03 Admin chat id written to logs | P2 | fixed | M3 commit |
| S-04 Unpinned pip-tools / pip-audit in CI | P3 | fixed | L2 commit |
| S-05 requirements.txt mostly unpinned | P3 | fixed (security-relevant pins) | L3 commit |
| S-06 No pre-commit secret scan | P3 | fixed | L4 commit |
| S-07 Admin check not constant-time | P3 | fixed | M3 commit |
| S-08 requirements.lock out of sync with the manifest | P2 | fixed | F2 |

- [x] S-08 `requirements.lock` was generated from a different manifest (94
  packages, missing `ccxt` and others), so installing it with
  `--require-hashes` shipped an image without `ccxt`. Fixed in F2: the stale
  lock is removed, the Dockerfile installs `requirements.txt` and asserts
  `import ccxt` at build time, and the CI audit now runs `pip-audit -r
  requirements.txt`. A regenerated hash-locked file can still be produced on
  Linux with the `lock-refresh` workflow and committed later; until then the
  direct pins in `requirements.txt` are the reproducible input.
- [x] The unused `web3`, `sqlalchemy`, `pydantic`, `alembic` declarations and
  the `web3` transitive family were removed in F1; `sqlalchemy` remains only as
  a `optuna` transitive dependency.

## Security re-audit 2026-11-02 (pass 2, commit 957f028)

Local report: `docs/local/audits/security-audit/security-audit-2026-11-02-yujtrade.md`.
Automated tools ran clean (gitleaks 0, semgrep only the known SQL false
positives, pip-audit 0 on the manifest, trivy only untracked `skills/`).

- [~] S-09 (P2, operator machine) A live CourtListener API key was in plaintext
  in `.perch/mcp.json`. F3 removed the literal value and now references
  `${COURTLISTENER_API_KEY}` / `${COURTLISTENER_TOKEN}` from the environment.
  The file is untracked and gitignored. blocked_by_operator: rotate the exposed
  key at CourtListener and export the new value in the environment; the old
  value is burned and must not be reused.
- [x] S-10 (P3, operator machine) F3 pinned the MCP package to
  `@iflow-mcp/blakeox-courtlistener-mcp@0.1.0`.
- [x] S-11 (info) F4 added `SECURITY.md`, `CONTRIBUTING.md` and
  `.github/CODEOWNERS` for OpenSSF Scorecard governance coverage. Replace the
  placeholder `@Yuj-Trade` owner in CODEOWNERS with the real reviewer.
- The `skills/` package-lock CVEs (body-parser, proxy-addr, qs) are in an
  untracked sample boilerplate, not shipped; no action.

## User profile 2026-11-06 - open items

Decision recorded under ADR-0013 section 7: the generator's quality gate reads
`min_volume_surge`, `min_trend_strength` and `min_confidence_threshold` through
`pre_change_gate_get()`, which falls back to the values the generator saw
before this change (`0.0`, `"MODERATE"`, `-inf`) whenever the stored value
equals the schema default. Without that fallback the new `DEFAULT_CONFIG` keys
silently activate a volume-surge gate in `SignalGenerator`, and the slow
determinism suite showed the two golden baselines changing (see
`tests/unit/app/test_profile_apply.py`).

Implemented per the owner implementation brief of 2026-11-06. Ambiguity
decisions recorded here; everything else follows the brief.

- [~] P-01 (P2) **Known gap: attestation is the only guard for most venues.**
  `permission_endpoint` is set for Binance and LBank only; every other venue
  has `None`, so `verify_key_permissions` returns
  `no_endpoint_attestation_required` and cannot check that a newly pasted key
  has the right permissions. The profile removes the venue from
  `exchange_attested_keys` on save or delete, which forces the re-check for
  the two venues that can be checked, but the others still rely on the
  operator pasting a correctly scoped key. A venue-side permission endpoint
  is the only real fix, and it is outside the codebase.
- [~] P-02 (P3) `exchange_attested_keys` removal is the only profile write to
  that key. Nothing in the profile code adds a venue to it, and a test asserts
  that. The venue must be re-attested through the operator path
  (the exchange service's own permission check) before a live submission is
  allowed.
- [x] P-03 (P3) Exchange secrets and provider secrets share the
  `runs/profile_keys.enc.json` file, one Fernet token per value, encrypted
  with the same `KeyEncryptor` as `.env`. Separate files were considered and
  rejected: one store keeps the backup and rotation procedure in one place.
- [x] P-04 (P3) Provider keys resolve the profile store first and then
  `SecretsManager`, because `SecretsManager` snapshots the provider keys as
  class attributes at import time. A save rebuilds the affected fetchers
  through `MarketDataProvider.rebuild_keyed_fetchers()` instead of mutating
  `SecretsManager` at import time.
- [x] P-05 (P3) Gateways are built per submission and closed after use, so a
  key change has no cached gateway to drop. The change also clears the venue's
  permission-cache entry and removes it from `reconciled_venues`, so the next
  submission rebuilds the gateway from the new key.
- [x] P-06 (P3) `initial_cash`, the provider settings
  (`coingecko_api_tier`, `coindesk_news_enabled`, `messari_enabled`), the
  notification policy, and the scheduler interval are cached at startup, so a
  save reports `applies after restart`. The paper ledger is never reset.
- [x] P-07 (P3) The schema holds `default` values so that one test can assert
  `default == ConfigManager.DEFAULT_CONFIG[key]`, while `DEFAULT_CONFIG` stays
  the source that the running code reads. A repeated literal in the schema
  would break that assertion, so the two are tied by the test, not by
  copy-paste.
- [x] P-08 (P3) Five data-provider keys are all optional. The code and this
  runbook state that the features degrade without them, and none of them is
  marked required.
- [x] P-09 (P3) The exchange venue list in the menu is filtered to
  `STATUS_READY`, which excludes Ourbit (`STATUS_PENDING_DOCS`) and keeps
  LBank, whose scope is `SCOPE_IRAN_ONLY`. LBank keys can be stored from the
  menu, but the access profile still decides whether the venue is reachable,
  and no profile command changes that.

## Integration remediation 2026-12-10 (second pass)

Final owner instruction (replaces the earlier R-01 to R-20 brief), executed
on `main` without stopping. Base HEAD `9e70357` (instructed base `6bb460a`
plus one `copyfile/copy.py` commit); all instructed report SHAs verified.
Decisions: ADR-0016. Evidence files live under
`$env:TEMP\yuj-evidence\` (`R-01.txt` ... `R-15.txt`, gate logs
`yuj-gate-*.txt`, `yuj-golden-B0.json`).

| Issue | Status | Evidence | Commit |
|---|---|---|---|
| R-01 `zip(strict=True)` lengths | no code change (documented, lengths guaranteed) | `R-01.txt` (11 sites in `6707af2`) | — (ADR-0016) |
| R-02 `e359289` format equivalence | verified equivalent, no change | `R-02.txt` (12 files, 0 AST differences) | — |
| R-03 profile test strength | fixed (guard tests) | `R-03.txt`, `R-03-diff.txt` (6 removed / 8 added asserts; none weakened) | `01b6868` |
| R-04 confidence rounding | no code change (recorder-only; category C for any production-path rounding, none found) | `R-04.txt`, `R-04-maxdiff.txt` (max abs diff 4.787e-07 over 64 signals) | — (ADR-0016) |
| R-05 domain coverage | fixed (tests per module) | `yuj-cov-B0.txt`, `yuj-gate-R05a/b/c.txt` | `b06bcc1`, `84ceb4f`, `94e758f`, `80d5a50`, `0988efd`, `a6a6520`, `89b1acb` |
| R-06 `OhlcvStore` WAL/busy_timeout | unconfirmed (already implemented; 0 failures in 2x200 concurrent writes) | `R-06.txt`, `R-06-concurrency.txt` | — |
| R-07 `except Exception` in execution paths | fixed (event veto fail-closed) | `R-07.txt`, `R-07-context2.txt` | `795e87a` |
| R-08 profile step rounding | fixed (`Decimal` ROUND_DOWN risk/leverage, ROUND_HALF_UP stop/target) | `R-08.txt`, `R-08-bankers.txt` | `b80f876` |
| R-09 lock and install | documented (4964 lines; 14/14 direct pins match; Windows dry-run fails on `nvidia-nccl-cu13`; Linux podman build + `import ccxt` ok) | `R-09.txt`, `R-09-pins.txt`, `R-09-dryrun.txt`, `R-09-podman.txt` | `5f3dc26` |
| R-10 slow suite and goldens | fixed (reset also clears the configured history path; goldens unchanged before/after) | `R-10.txt`, `R-10-slow.txt`, `R-10-diff.txt` (initial failure reproduced: 60 generated signals from a polluted scratch history DB) | `e268ea7` |
| R-11 paper/exchange sizing parity | no code change (existing parity test; synthetic divergence detected: 1000.0 vs 500.0) | `R-11.txt`, `R-11-divergence.txt` | — |
| R-12 docs and counts | fixed (ADR-0016, this table, implementation log, gate counts) | this section | this commit |
| R-13 untracked files and secret scan | report only — امنیتی-بحرانی؛ نیازمند اقدام مالک (چرخش کلید): prescribed scan matched keyword words (`secret`/`token`/`password`) at `PROFILE_IMPLEMENTATION_REPORT.md:49,69,80,83,98,129,138,139,160` and `i18n_dump.txt:85,121,154,155`; matched values were never printed, files untouched and uncommitted; HEAD match is the dummy PEM at `tests/unit/trading/test_exchange_credentials.py:72`; `docs/remediation` diff is 1 file, 1+/1- | `R-13.txt`, `R-13-kinds.txt` | — |
| R-14 ML path and decorrelation | no code change (documented; changing features needs retraining) | `R-14.txt` (`modeling/models.py:44,53,57,58,173,180,231,356,475,483,516,664`, `model_manager.py:269,557`, `optimization.py:170`) | — |
| R-15 Q-04 CVaR monotonicity / Q-06 / G-23 | category C for Q-04 (xfail recorded; owner decision) / documented | `R-15.txt` (227/500 violations) | `16b658d` |
| R-16 Q-05 off-universe symbol in enforce | category C (needs a behavior proposal; owner) | Q-05 above | — |
| R-17 Q-02 portfolio Prometheus metric | category C (owner) | Q-02 above | — |
| R-18 intrabar feed, roadmap sections 7-8 | category C (new capability; owner) — proposal awaiting approval (`openspec/changes/add-intrabar-outcome-feed/`, no runtime code; section 8 spec not in repo, owner to supply). Third pass S13. | `S13-before.txt` | `add-intrabar-outcome-feed` proposal (uncommitted SHA: see third-pass table S16) |
| R-19 default-off features and shadow mode | category C (documented only; keys from `ConfigManager.DEFAULT_CONFIG`, no change) | `R-19-defaults.txt` | — |
| R-20 ADR-0011..0014, docker-compose, exchange layer, key rotation | category C (owner) — third pass S14 verified sandbox expectations against pinned ccxt (12 venues set), secret-encoding test vectors confirmed with ccxt for coinbase/bullish; Ourbit/LBank/client_id/I-03 remain owner-blocked (proposal in `docs/exchange-reconciliation-proposal.md`) | `S14-before.txt` | sandbox registry update in S14 commit |

R-07 remaining sites, classified: exchange submission/port/reconciliation
failures already return explicit `ok=False`/blocker results and log;
permission verdict failure is fail-closed (`False`); gateway close and
notification failures log at debug/error and change no order outcome;
sizing input failure returns `(0.0, "portfolio_unavailable")` and
`execute_signal` returns explicit `ok=False` reasons on every path;
meta-label, portfolio-view, orderbook and outcome-dispatch failures log
and degrade to an explicit `None`/empty/refusal that callers check, except
the event-veto case fixed above. R-19 keys recorded without change include
`enable_scheduled_analysis`, `model_auto_train_on_predict`,
`feature_store_enabled`, `metrics_enabled`, `portfolio_risk_mode`,
`meta_label_mode`, `event_veto_mode`, `outcome_notifications_mode`,
`orderbook_recorder_enabled`, `llm_enabled`, `execution_dry_run`,
`exchange_live_enabled` and the `model_learning`/`paper_cost_model`
groups, all at their shipped defaults.

## Integration remediation 2026-12-11 (third pass, S0 to S18)

Final owner instruction (replaces the second-pass brief), executed on
`main` without stopping. Base: instructed `6bb460a` plus `9e70357`
(their start), HEAD `15e5cdf` (end of pass two); bundle
`yuj-pre-v3.bundle`; golden hashes equal to pass-two B0 throughout.
S0 note: `9e70357` touched only `copyfile/copy.py` (the pre-existing
exporter commit); recorded here as the base discrepancy, code
unchanged. Decisions: ADR-0017. Evidence under
`$env:TEMP\yuj-evidence\Sx-*.txt`.

### Steps S0–S15

| Step | Status | Evidence | Commit |
|---|---|---|---|
| S0 baseline bundle/gate/hash | done, no code change | `S0-before.txt`, `yuj-gate-S0.txt` (2521 passed) | — |
| S1 determinism isolation (R-10 incident) | fixed; configured history file deleted in pass two, recovery is an operator action (priority high) | `S1-before.txt`, `S1-slow-runs2.txt` (2 slow runs, real-path metadata unchanged, 20 passed) | `c874920` |
| S2 prior-pass claims review | fixed (shadow raise limited to enforce; Decimal boundary tests; no pragma/omit; OhlcvStore confirmed) | `S2-before.txt`, `S2-gate.txt` | `90536cb`, `c2b0c9e` |
| S3 credential-bearing reports | ignored via `.gitignore`; owner rotation/deletion pending | `S3-before.txt` | `269001d` |
| S4 Q-04 CVaR guard | closed with evidence (ADR-0017; 0/42 golden sizes changed) | `S4-before.txt`, `S4-gate.txt`, `S4-slow.txt` | `3e6562d` |
| S5 Q-05 explicit reason | fixed; fallback remains owner decision | `S5-before.txt`, `S5-gate.txt` | `b91c8ba` |
| S6 Q-02 portfolio metrics | closed (`yujtrade_portfolio_decisions_total`, `yujtrade_portfolio_view_builds_total`, gated on `metrics_enabled`) | `S6-before.txt`, `S6-gate.txt` | `b3d2f45` |
| S7 G-23 shared connection | attempted, reverted uncommitted (non-daemon aiosqlite threads block exit); G-23 stays accepted | this section S7 note in G-23/Q-04 area | `e74d4cf` (docs) |
| S8 ML decorrelation | documented only (design: scoring-path only) | `S8-before.txt` | `8f16471` |
| S9 Q-06 last-close reference | recorded as accepted design decision | this section | `f70bd05` |
| S10 requirements sync test | added, green (lock already in sync) | `S10-before.txt`, `S10-gate.txt` | `e5a641b` |
| S11 docker-compose | added; `podman compose config` exit 0; no-secrets test green | `S11-before.txt`, `S11-gate.txt` | `117f077` |
| S12 rollout plan | docs only, no default changed | `docs/rollout-plan.md` | `ebed5f7` |
| S13 intrabar proposal | proposal awaiting owner approval; no runtime code; section 8 spec missing from repo | `S13-before.txt` | `d022e73` |
| S14 exchange verification | sandbox expectations set from pinned ccxt (12 venues); secret vectors confirmed with ccxt; Ourbit/LBank/client_id/I-03 owner-blocked | `S14-before.txt`, `S14-gate.txt` | `f2dde6c` |
| S15 ADR-0011..0014 checklists | owner acceptance checklists added; statuses unchanged (`proposed`) | `docs/operator_pending.md` §18 | `67a569d` |

### R-01 to R-20 in this pass

| Issue | Third-pass status |
|---|---|
| R-01 | confirmed documented (ADR-0016), no change |
| R-02 | confirmed equivalent, no change |
| R-03 | guard tests retained; S2 sample audit found value asserts throughout |
| R-04 | measurement stands (max deviation 4.787e-07), no change |
| R-05 | coverage re-verified ≥90% at every domain-touching gate |
| R-06 | re-confirmed WAL/busy_timeout/schema-once by grep (S2) |
| R-07 | refined in S2 (raise only in enforce) |
| R-08 | boundary tests extended in S2 (1.1999→1.2, 1.2999→1.3, zero, negative, non-numeric) |
| R-09 | lock unchanged; sync now enforced by S10 test |
| R-10 | superseded by S1 (isolation fix; incident recorded) |
| R-11 | stands (parity test divergence-verified in pass two) |
| R-12 | superseded by S16 (this section) |
| R-13 | superseded by S3 (gitignore + owner rotation) |
| R-14 | superseded by S8 (documented design confirmation) |
| R-15/Q-04 | closed by S4 (ADR-0017) |
| R-16/Q-05 | S5 reason recorded; fallback owner decision |
| R-17/Q-02 | closed by S6 |
| R-18 | S13 proposal awaiting approval; section 8 spec missing |
| R-19 | S12 rollout plan (no defaults changed) |
| R-20 | S14 verification + S15 checklists; Ourbit/LBank/client_id/I-03 owner-blocked |

## Decisions recorded by capability completion

### A1 — PBO (CSCV) corrected (2026-12-12)

`domain/validation_stats.pbo_cscv` had two bugs: combinations used block
indices as row indices (rows past the first `splits` rows never entered
any sample), and the OOS rank was descending, so a winner that also won
out of sample counted as overfit. Both are fixed: samples are the actual
`_blocks` rows in time order, and the rank is the ascending midrank
(`r = 1 + below + 0.5 * tied`, overfit when `logit(r/(N+1)) <= 0`). The
dominant-configuration reproduction now returns `0.0` (was `1.0`); the
constant-series premise of the old pass-two test was false (both Sharpes
tie at 0) and is replaced by a numerically verified construction plus a
seeded reference comparison. PBO is not in any golden baseline.

### A2 — Trial registry v2 and correct study statistics inputs (2026-12-12)

`TrialRegistry` gains `objective` and `series_kind` columns (migration
via `PRAGMA table_info` + guarded `ALTER TABLE`; pre-existing rows read
as `legacy` and are excluded from statistics). Walk-forward trials now
record the concatenated per-fold out-of-sample series with
`series_kind=walk_forward_oos`, `sharpe` = domain Sharpe of that series
and `objective` = the unchanged purged Optuna score; custom
`validation_runner` trials record `unavailable` (sharpe 0, n_obs 0,
empty series). `domain.validation_stats.study_statistics` is the single
statistics implementation (optimizer and `validate_study` delegate to
it): DSR/PBO use valid trials only, with `pbo_reason` in
`ok|too_few_trials|length_mismatch|identical_configurations`.
Verified: `WalkForwardValidator.split` test windows are disjoint
(`test_test_windows_are_disjoint`), so no deduplication was needed
before concatenation. CPCV recording remains legacy until A3.

### A3 — CPCV full paths and median-path recording (2026-12-12)

`domain.cpcv.cpcv_full_paths` builds the `phi = C(groups-1, test_groups-1)`
full paths: path `p` takes occurrence `p` of every group, so each path
covers every observation exactly once and every (split, group) pair is
used exactly once. The CPCV objective is now the median path Sharpe
(median path chosen by closeness to the median, ties to the lower path
index), recorded as `cpcv_median_path` with the median path's returns
and `n_obs` = the full observation count — fixing the old statistic
that concatenated overlapping splits (e.g. 160 entries for 40
observations at groups=5, test_groups=2). `cpcv_report` no longer uses
a `0.0` DSR benchmark: without benchmark inputs its `deflated_sharpe`
is `None`. The walk-forward scheme and its default are unchanged.

### A4 — Validation gate implemented default-off; no study-consuming promotion path (2026-12-12)

`evaluate_promotion` accepts optional `validation_stats` plus
`validation_gate_mode` (`off` default), `validation_gate_max_pbo`
(0.5) and `validation_gate_min_dsr` (0.95) from
`ConfigManager.DEFAULT_CONFIG`. Shadow logs one
`validation_gate_shadow: decision=... reasons=...` line; enforce
refuses on fail and fails closed on any `None` statistic. No promotion
path consumes optimizer study results: both callers
(`modeling/learner.py`, `scripts/train_models.py`) promote from
out-of-sample metrics only, so the gate is advisory until one exists.
Owner decision: confirm both thresholds before any enforce use.
Decision record: ADR-0018.

### B1 — Single funding term in execution model v3 (2026-12-12)

`ExecutionCostV3.cost_per_unit` previously added its signed funding
term on top of the v2 cost, which already contains the legacy
side-agnostic funding term: a long paid funding twice (0.4 instead of
0.2 on the brief's reproduction) and a short's funding income was
cancelled (0.0 instead of -0.2). The v2 cost is now split into a
fees-and-slippage helper; v2 output is bit-identical (200 seeded
inputs, exact float equality against a literal copy of the old
formula), and v3 is fees/slippage + impact + exactly one signed
funding term (positive rate: longs pay, shorts receive). v3 remains
off by default (`execution_model_version` default v2).

### B2 — Paper v3 funding parity (2026-12-12)

When the paper engine holds an `ExecutionCostV3`, funding at close is
`execution_cost.funding_fraction(side, holding_hours) * entry_price *
quantity` (signed, whole funding periods), matching the simulator v3
within 1e-12 for buy and sell. Without an execution cost the legacy
continuous formula is unchanged bit-for-bit.

### C1 — HMM filter over a fixed history window (2026-12-12)

`RegimeService.resolve` filtered only the last observation, discarding
the burn-in history (reproduction: 30 bear observations plus one mild
bull observation read bull at 0.742 last-only versus bear at 0.814 over
history). It now filters the last `regime_filter_window` observations
(default 200, minimum 2) and takes the final state, for both `hmm` and
`hmm_shadow`; heuristic mode is unchanged. HMMParameters standardization
statistics are persisted next (C2).

### C2 — Persisted HMM standardization statistics (2026-12-12)

`HMMParameters` gains `observation_mean`/`observation_deviation`
(default empty for compatibility); `fit_regime` stores the training
window's statistics and the sidecar payload carries them. Artifacts
without valid statistics are unusable in `hmm`/`hmm_shadow`
(`regime artifact lacks standardization statistics; retrain`, fail-safe
unknown) — retraining regime artifacts with `scripts/train_regime.py`
is an operator action. `resolve` now scales with the stored statistics,
never the current window's. Runbook section 24 (F1) records the
artifact contract.

### C3 — Entry-time HMM state for calibration (2026-12-12)

`TradingSignal.hmm_state` is set at generation from the resolved regime,
stored in tracker details next to `threshold_regime`, and recorded by
`_store_resolution` as the entry-time state (`hmm_state_source='entry'`;
absent values record `None`/`'legacy'` — resolution-time
`RegimeService.last_state` is no longer consulted). `PaperLedger` gains
`hmm_state_source` via guarded ALTER (pre-existing rows read
`resolution`); `load_labeled_resolutions` now returns both fields, and
`train_regime._state_stats` calibrates only from `entry` rows with a
non-empty state. Runbook section 24 (F1) records the contract.

### C4 — Artifact cache with refresh (2026-12-12)

New `common/artifact_cache.py`: `ArtifactCache.get(key, loader,
fingerprint, clock=...)` caches loaded values while the fingerprint
(artifact directory + sidecar/metadata mtime) is unchanged, caches
`None` (missing artifact) for `artifact_refresh_seconds` (new key,
default 300, must be ≥ 0) before retrying, and reloads on fingerprint
change. `RegimeService.parameters_for`, regime multiplier lookups and
`MetaLabelService.model_for` use it, so an artifact promoted after
startup is picked up without a restart and multiplier lookups no
longer read registry metadata from disk on every sizing call.

### D1 — Consistent meta-label behavior in sizing (2026-12-12)

`TradingService.size_signal` now primes the meta-label service (when not
`off`) before sizing, matching ranking. `_kelly_inputs` reports
availability: in `enforce` mode a missing probability refuses sizing
with `meta:unavailable` instead of silently falling back to
win-rate 0.5 / payoff 2.0. Shadow and off sizing are unchanged.

### E2 — Timezone-safe event veto window (2026-12-12)

`EventExtractor._store` now stores `published_at` normalized to UTC,
and `EventVetoService.blocked_assets` compares with
`julianday(published_at) >= julianday(cutoff)` instead of text
comparison, so offset timestamps (e.g. `10:00+03:30` = 06:30 UTC) fall
on the correct side of the window. Verified against the target
Python SQLite (julianday handles offsets). Runbook section 25 (F1)
records the event layer.

### E4 — Scheduled event extraction, default off (2026-12-12)

`extract_events_from_news(config, client, news_fetcher, store_path,
currencies, kind, symbols)` in `analysis/event_extractor.py` holds the
fetch+extract body formerly in `scripts/extract_events.py` (the script
now delegates; exit codes and printed counts are unchanged). `main`
starts `_event_extraction_loop` only when both
`event_extraction_enabled` (new key, default `false`) and `llm_enabled`
are true; it records `event_extraction` job runs in the scheduler
store (minimum interval 5 minutes, default 60; currencies default
`["BTC", "ETH"]`) and continues after failures. The LLM budget stays
enforced by `LlmClient` (E3). Runbook section 25 (F1) documents the
manual and scheduled paths. Loop states are pinned by
`test_loop_returns_when_extraction_disabled`,
`test_success_records_success_in_scheduler_store`,
`test_exception_records_failed_row_with_error_text`, and
`test_interval_below_five_is_clamped_and_logged`.

### D2 — Meta-label feature-set contract (2026-12-12)

`MetaLabelFit` gains `store_feature_set_hash` over base features only
(the model-side `feature_set_hash` still covers the full feature list
including auxiliaries; both are written to payload and metadata).
`raw_probability` raises `ValueError` for any missing model feature
instead of imputing 0.0 (the service already maps that to `None`).
Inference filters stored vectors by the store hash, training groups
rows by store hash and trains only the largest group meeting
`min_samples` (others logged as skipped), and artifacts without a
store hash are unusable (`...; retrain`) — retraining meta artifacts
is an operator action. Runbook section 21 (F1) records this.

### D3 — Startup dependency checks (2026-12-12)

`MainApp._check_startup_dependencies` runs once at startup after the
stack is built: meta-label in shadow/enforce without
`feature_store_enabled` refuses to start with exit code 2 (through the
existing cleanup path); event veto in shadow/enforce without
`llm_enabled` logs one warning (the store may still be populated by
`scripts/extract_events.py`); regime in hmm/hmm_shadow with no artifact
for any configured symbol/timeframe logs one warning. Off modes are
never refused. Runbook sections 21 and 25 (F1) record the rollout.

### BLOCKED by capability completion

- **Section 7 runtime (real intrabar feed / websocket)**: blocked on
  owner approval of `openspec/changes/add-intrabar-outcome-feed/`
  (data-source choice in its design.md). `NullIntrabarPriceFeed` is
  unchanged. Needed: owner decision. Evidence: `S13-before.txt`.
- **Section 8 (autonomous research agent)**: blocked — no specification
  exists in this repository. Needed: owner supplies the spec text.
  Evidence: `S13-before.txt`, operator_pending section 16.
- **Live execution / live gates / exchange adapters / permission
  endpoints / withdrawal paths**: out of scope by brief section 5.2;
  unchanged. Needed: a future brief. Owner: operator.
- **Operator items (brief 5.3)**: key rotation and deletion of the
  credential-bearing reports, Redis/Binance/CoinDesk/Messari/
  CryptoPanic host work, enterprise plans, sandbox probes, the Q-01
  14-day shadow soak, real-data training/holdout, and enabling modes
  in `config.json` were not performed. Tracked in
  `docs/operator_pending.md` sections 13–19.
- **Capability steps**: none of S0/A1–A4/B1–B2/C1–C4/D1–D4/E1–E4/X1/F1
  ended BLOCKED or BLOCKED-DEP in this run. (Third-pass S7, from the
  previous brief, remains reverted with G-23 accepted; see the G-23
  entry above.)

### R1 — CPCV scoring leakage fixed (2026-12-13)

`HyperparameterOptimizer._default_validation_series` assumed a
contiguous past train block: for a mid-data CPCV test block the
history contained future train rows ahead of the test rows, and
returns used one `shift(1)` across disjoint blocks (first row of
block 2 against the last close of block 1; first row of block 1
against the final close of the whole series). Confirmed by executing
a recording dummy model (old code: 29 of 37 inputs for the first
test row dated after its block) and with a real XGBoost model on
synthetic data (future rows placed before the target row change 78
of 101 last-row `create_features` values, so the leak reached model
inputs through the feature path). Fixed: per-row chronological
prefix (preceding train rows, last 500, plus test rows up to the
current row) and block-wise previous closes. Walk-forward inputs
and returns are pinned unchanged by test. The walk-forward purge/
embargo index test never saw this because it checked split indexes,
not model inputs. CPCV objective values change; the default scheme
and golden baselines do not.

### R2 — CPCV lower-median definition (2026-12-13, owner decision)

For even path counts the recorded value was the path closest to the
arithmetic midpoint of the two middle Sharpes (input-order
dependent, sometimes outside the middle pair). Owner decision: the
median is the lower median `S_(ceil(phi/2))`, representative path =
lowest index attaining it; objective, recorded sharpe and
`cpcv_report` all use it, keeping
`sharpe(returns) == sharpe == objective`. Odd phi (shipped defaults
phi=5) unchanged. ADR-0018 amended.

### R3 — Precise PBO failure reason (2026-12-13)

`study_statistics` mapped every `ValueError` from `pbo_cscv` to
`length_mismatch`. Split validity (even, >= 4, <= length) is now
checked explicitly and reported as `invalid_splits`; indivisible
lengths stay `length_mismatch`. ADR-0018 enum amended.

### R4 — Validation gate startup refusal (2026-12-13, owner decision)

The DSR/PBO chain has no producer or consumer in production code
(`evaluate_promotion` callers pass no statistics,
`HyperparameterOptimizer` is never built, no path records trials).
Owner decision: `validation_gate_mode=enforce` now refuses startup
with exit 2 (D3 pattern) instead of silently doing nothing;
`shadow` warns once that it has no effect. Thresholds remain
unconfirmed and unused; shadow/enforce prerequisites are recorded
in ADR-0018 (real producer first, then a reviewed shadow period
plus written owner confirmation for enforce).

### R5 — Environment determinism deviation (pre-existing, 2026-12-13)

In this sandbox environment
`test_baselines_reproduce_byte_identical` fails both at the base
commit `a397c34` and after R1–R4 (19 of 20 slow tests pass, run
twice): the generated signals baseline differs from the committed
file in exactly 2 fields of 1 of 64 records
(`risk_reward_ratio`, `target`, ~1e-15 relative) — floating-point
round-off (the run logs TensorFlow oneDNN's computation-order
notice). The backtest baseline reproduces byte-identical. No golden
file was changed by R1–R4 (`git diff a397c34..HEAD` touches no
golden path). Two pre-existing drifts noted for the owner, not
fixed here: the `signals_baseline.json` entry in
`tests/golden/golden.sha256` does not match the committed file
(backtest entry matches), and the sandbox venv trampoline points at
a missing base interpreter, so gates here run via `PYTHONPATH` to
`Main/Lib/site-packages` with the system Python 3.13.

### Owner decisions

- **Q-05 fallback** (per-symbol sizing outside the universe): needs an
  owner-approved risk threshold; conservative refusal stands (S5
  explicit reason). Operator_pending section 15.
- **Validation gate thresholds** (`validation_gate_max_pbo=0.5`,
  `validation_gate_min_dsr=0.95`): still unconfirmed and unused
  (R4, 2026-12-13); `enforce` refuses startup until a consumer
  exists, and written confirmation plus a reviewed shadow period
  are prerequisites for any enforce use.
- **I-03** balance/fee reconciliation baseline, **I-04** client order
  id support, **I-05** LBank permission rule, **I-06** Ourbit official
  documentation, **I-07** sandbox expectations/probe, **L-06** older
  signals via `/exchange_execute`: all undecided by design here;
  questions recorded in operator_pending sections 17–19 and
  `docs/exchange-reconciliation-proposal.md`.
- **G-13, G-24, G-25, G-26**: unchanged accepted/by-design items; not
  decided in this run.
- **P-01**: most venues have no permission endpoint; attestation is
  the only guard until venue endpoints exist (operator item).
- **Proposals first (brief 5.5)**: memoized run-level fetches, feature
  store for training reuse, and `add-asset-reference-store` remain
  proposal-only and were not implemented.
- **ADR-0011..0014 acceptance**: checklists in operator_pending
  section 18; statuses remain `proposed` until the operator confirms
  in writing.

## Presentation upgrade 2026-12-14 - noted

- **Noted (not a task)**: bot replies outside the profile menus are
  English-only. Profile menu strings stay bilingual through
  `app/profile_i18n.py`; no language is added by the presentation
  upgrade. Decision D6 in
  `docs/remediation/presentation-upgrade-2026-12-14.md`; contract in
  `docs/presentation-style.md` (Language rule).
