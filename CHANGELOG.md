# Changelog

All notable changes to this project are documented here.
This project follows Semantic Versioning.

## [Unreleased]

Capability completion pass (2026-12-12), one bullet per step:

- A1: PBO (CSCV) corrected — real block sampling and ascending midrank (dominant case 1.0 → 0.0).
- A2: Trial registry v2 (`objective`, `series_kind`, legacy migration); single domain `study_statistics`; walk-forward series recorded correctly.
- A3: CPCV full paths; median-path objective recorded as `cpcv_median_path`; `cpcv_report` benchmark only when inputs are provided.
- A4: Validation gate on promotion decisions, default off (no caller passes study statistics yet).
- B1: Execution model v3 charges funding exactly once with sign (v2 bit-identical).
- B2: Paper engine v3 funding parity with the simulator.
- C1: HMM filter runs over a fixed history window (`regime_filter_window`, default 200).
- C2: HMM standardization statistics persisted in artifacts; stat-less artifacts fail safe.
- C3: Regime calibration uses entry-time states (`hmm_state_source`).
- C4: Shared artifact cache with fingerprint + refresh for regime and meta-label loads.
- D1: Sizing primes meta-label; enforce without probability returns `meta:unavailable`.
- D2: Meta feature-set contract (store hash, no imputation, hash-filtered lookup, grouped training).
- D3: Startup dependency checks (meta needs the feature store; veto/regime warnings).
- D4: Meta probability cache bounded at 5000 entries.
- E1: News fields XML-escaped in LLM prompts (control chars stripped, titles capped).
- E2: Timezone-safe event veto window (UTC storage + `julianday` comparison).
- E3: Thread-safe LLM budget (slot reserved under lock).
- E4: Scheduled event extraction loop (default off, both enable keys required).
- R1: CPCV scoring leakage fixed — chronological prefix history and block-wise returns (walk-forward unchanged).
- R2: CPCV median is the lower median for even path counts (owner decision; odd counts unchanged).
- R3: `study_statistics` reports `invalid_splits` separately from `length_mismatch`.
- R4: Startup refuses `validation_gate_mode=enforce` (no consumer exists yet); `shadow` warns it has no effect.
- X1: Portfolio-risk defaults re-verified against runbook section 19 (no change).
- S1–S16 (third pass): determinism isolation after the configured-history incident, CVaR guard (ADR-0017), outside-universe reason, gated portfolio metrics, compose file, rollout plan, intrabar proposal, ADR checklists.

## [4.4.1] - 2026-12-25

Release label `4.4.1` (annotated tag `v4.4.1`); `app_version` in
`ConfigManager.DEFAULT_CONFIG` stays `6.0.5`. Post-4.4.0 startup fixes
from the first live run: the bot now starts cleanly and a second
instance is refused instead of fighting over Telegram polling.

### Fixed

- Startup crash: `TradingService` used `self.regime_model` before
  assigning it, so `create_trading_stack()` raised `AttributeError`
  on every real startup (unit tests mocked the stack and missed it).
  A direct construction regression test covers the wiring.
- Telegram polling `Conflict` errors when a second instance was
  started: `main.py` now holds `runs/bot_instance.lock` and refuses
  to start a duplicate polling instance with exit code 2 and a clear
  log line. Startup tests run in `tmp_path` so the real lock cannot
  interfere.
- Flaky Redis suppression-report test: `ResilientRedis` accepts an
  injectable clock and the test advances a fake clock instead of
  sleeping.

Verified live after the fixes: single-instance start via
`python main.py`, quick analysis through the real handler path
(completed, `last_errors=0`), full default gate 2841 passed.

## [4.4.0] - 2026-12-24

Release label `4.4.0` (annotated tag `v4.4.0`); `app_version` in
`ConfigManager.DEFAULT_CONFIG` stays `6.0.5`. Remediation run
2026-12-22/23 (S0-S10, `docs/remediation/remaining-issues-run.md`):
closes the model-quarantine legacy-load bypass and lifecycle, extends
hermetic test isolation to `models/`, wires the default trial objective
and the scheduled source-health/weekly notifications, and validates
every OpenSpec change under `--strict`.

### Added

- `scripts/release_quarantine.py`: releases one quarantined model key
  only after verifying metadata and file hashes, writing the
  `current.json` pointer atomically and then removing only that key
  atomically; any failure changes nothing.
- Default trial objective for `scripts/run_trial_study.py`
  (`--symbol`, `--timeframe`, `--model-type`): local stored candles
  only, temporary artifact root, optimizer walk-forward score
  aggregated by `purged_objective_score`; insufficient data exits 2
  writing nothing.
- Scheduled source-health transition alerts and the weekly
  performance report, wired into the existing scheduled analysis loop
  (both default off, profile and quiet-hours aware; weekly state
  persisted under `runs/`).

### Fixed

- Quarantine bypass: `ModelManager.get_model` no longer falls back to
  legacy `models/` files for quarantined keys, unreadable quarantine
  files, or registry versions without a current pointer; all 13
  quarantined keys now resolve untrained despite legacy files present.
- Quarantine lifecycle: promotion raises for quarantined keys,
  training stores versions without promoting or caching them, and the
  train script and learner report quarantined/promotion_failed.
- Test isolation: `models/` write guard and tmp-redirected model-path
  defaults in the hermetic fixtures.

### Changed

- OpenSpec waiver lines removed after `--strict` validation of all 10
  active changes (2026-12-23, ahead of the 2026-12-31 deadline).

## [4.3.0] - 2026-12-22

Release label `4.3.0` (annotated tag `v4.3.0`); `app_version` in
`ConfigManager.DEFAULT_CONFIG` stays `6.0.5`. Consolidates the
presentation upgrade, integration runs v2/v3 and the
standard-decisions run: Telegram presentation contract and
read-only commands, hermetic test isolation, and the INC-1 pointer
restoration/quarantine.

### Added

- Telegram presentation contract (`docs/presentation-style.md`):
  MarkdownV2 command replies, plain-text C2 notifications, shared
  `domain/presentation.py` number helpers, frozen emoji allow-list.
- Read-only Telegram commands: `/models`, `/outcomes [n]`, `/digest`,
  `/validation`, `/events [severity]` with paging
  (`app/telegram_paging.py`), bilingual strings (`app/bot_i18n.py`),
  and typed read ports/adapters; source-health alert evaluation and
  weekly report text (both default off, unwired pending OD-SCHED-C8C9).
- Trial-study CLI (`scripts/run_trial_study.py`) with an injectable
  objective (default empty; never run by the agent).
- Operator quarantine for model artifacts (`runs/quarantine.json`
  honored by `ArtifactRegistry`, fail-closed when malformed).
- Hermetic test runtime: call-time default paths, tmp-mapped
  fixtures, and a per-test write guard for `runs/` and `artifacts/`.

### Fixed / Changed

- Legacy `ENCRYPTION_PASSWORD` is detected and logged (never read);
  missing encryption salt with encrypted material refuses startup
  before stack creation (exit 2).
- Event-veto startup warnings name each missing flag separately.
- Validation gate inputs wired into training promotion (shadow
  evaluated with `validation_stats=None`; enforce refused).
- `latest_study_summary` logs query errors instead of returning
  `None` silently.
- Cached OHLCV returns are sliced to the requested limit; 1M
  coverage derives month lengths from candle timestamps.
- Learning-review default output moved to
  `runs/learning-review-latest.md`; golden manifest synced to the
  current signals baseline hash.
- INC-1 recovery: 27 artifact pointers restored to verified
  pre-window versions, 13 keys quarantined; 2 test-written indicator
  rows removed.

## [4.1.0] - 2026-11-06

Release label `4.1.0` (annotated tag `v4.1.0`); `app_version` in
`ConfigManager.DEFAULT_CONFIG` stays `6.0.5`. Adds correlation-aware portfolio
risk, ships in mode `off`, and aligns the documentation with the code.

### Added

- `domain/portfolio_risk.py` (stdlib only, `mypy domain` strict): correlation,
  average-linkage clustering, HRP weights, book series, CVaR95, effective bets,
  the marginal-scale solver, the correlation penalty and the budget factor.
- `analysis/portfolio_covariance.py`: `build_portfolio_risk_view` over the
  existing `1d` OHLCV path — inner-joined timestamps, minimum overlap with no
  zero fill, log returns, Ledoit-Wolf covariance.
- `trading/portfolio_risk_service.py`: `PortfolioRiskConfig`,
  `build_portfolio_risk_config` with bounds validation, and
  `PortfolioRiskService` with cycle and daily memoization.
- `PortfolioManager.signed_weights` (LONG positive, SHORT negative).
- `SignalRanking.select_diversified`; `rank_signals` is unchanged.
- `PortfolioRiskUnavailable` in `common/exceptions.py`.
- Eleven operator-only config keys in `ConfigManager.DEFAULT_CONFIG`
  (`portfolio_risk_mode` and the ten caps), absent from the profile schema.
- Documentation: `docs/adr/ADR-0014-portfolio-correlation-risk.md`,
  `docs/architecture.md` section, `docs/runbook.md` section 19, README key
  table and risk section, `docs/open_issues.md` entry, implementation log.

### Changed

- `services/trading_service.py`: `create_trading_stack()` builds the
  `PortfolioRiskService`; the ranking step and `size_signal_for` gained the
  optional portfolio risk check; `app/telegram_bot.py` reports the mode in
  `/risk` and builds the daily view before `/paper`.

### Security

- Mode `off` keeps the release byte-identical to `6.0.5`; `shadow` and
  `enforce` are operator decisions recorded in `config.json`, never in a
  tracked file.

## [6.0.5] - 2026-11-06

Minor release. Adds the Telegram Profile menu for managing exchange API keys,
data-provider keys, and all personalizable trading settings. Defaults reproduce
current behavior exactly; golden baselines are unchanged.

### Added

- Profile schema (`config/profile_schema.py`) with 47 personalizable settings
  across 8 sections: risk, stop/target, analysis, notifications, paper costs,
  reporting, exchange keys, service keys
- Encrypted key store (`runs/profile_keys.enc.json`) using KeyEncryptor;
  one Fernet token per value; atomic writes with 600 permissions
- Profile lookup order: profile store first, then `.env` encrypted path
- Telegram `/start` third row: `⚙️ Profile` with submenus and pending text input
- In-place risk config updates; cost model engine rebuild; provider fetcher
  rebuild on key save; attestation reset on key change (removal only)
- Operator-only exclusions enforced; no access profile changes from Telegram

### Fixed

- Signal generator gate fallback preserves pre-change behavior when profile
  defaults apply (`pre_change_gate_get`)

## [6.0.4] - 2026-11-04

Patch release. Makes the operator scripts runnable again from the command line.

### Fixed

- `python scripts/train_models.py` (and every other project script invoked
  directly) failed with `ModuleNotFoundError: No module named 'common'`:
  running a file inside `scripts/` puts `scripts/` first on `sys.path`, so the
  repository root was never importable. Five scripts
  (`train_models`, `encrypt_keys`, `exchange_shadow_report`,
  `probe_exchanges`, `seed_exchange_env_names`) now insert the repository root
  into `sys.path` before importing project code, matching the pattern already
  used by the other scripts. A regression test runs every eligible script in a
  subprocess and fails on any import error.

## [6.0.3] - 2026-11-04

Patch release. Hardens Telegram startup against transient network failures and
stops the bot token from leaking into logs.

### Fixed

- Telegram startup crashed with a full traceback when `api.telegram.org` was
  unreachable (`httpx.ConnectTimeout` during `application.initialize()`).
  Startup now retries `initialize`/`start`/`start_polling` up to four times with
  exponential backoff, honours `RetryAfter`, and on final failure raises a clean
  `RuntimeError` logged without a traceback.
- The bot token was printed in traceback frames (the `https://api.telegram.org/
  bot<id>:<token>` URL). The logger patcher now redacts the `bot<id>:<token>`
  pattern from messages and exception values before any sink renders them.

## [6.0.2] - 2026-11-04

Patch release from a full run and analysis. Fixes a Telegram error-handling
gap and makes the weekly/monthly analysis pass against real venue history.

### Fixed

- No Telegram error handler was registered, so a transient transport failure
  (for example `httpx.ConnectTimeout` on `start`) logged the full "No error
  handlers are registered" traceback. The bot now registers `handle_error`,
  which absorbs `TimedOut`, `NetworkError`, `RetryAfter`, `Forbidden` and
  `BadRequest` as warnings and only logs an unexpected error at error level.
  `_reply` and the `/start` reply also swallow `TimedOut`/`NetworkError` so a
  slow network no longer surfaces as an exception.
- `min_data_points` for `1w` (200) and `1M` (150) exceeded the history real
  venues expose; for example Binance returns 112 monthly candles for BTC and
  43 for SUI, so `validate_data_quality` rejected every weekly/monthly
  analysis with `Insufficient data`. Lowered to `1w` 150 and `1M` 40, which
  still leaves enough candles for the long-term indicators and lets every
  symbol in the list analyze. The backtesting window tests now derive the
  expected window count from the constant instead of a hardcoded 150.

## [6.0.1] - 2026-11-04

Patch release from a full run analysis. Fixes two data-layer defects that made
weekly and monthly analysis fail and blocked range fetches during startup.

### Fixed

- OHLCV gap detection rejected every weekly and monthly series. The repair
  check built its expected grid with a calendar rule anchored on the wrong day
  (`1W` aligns to Sunday, `1M` used a fixed `30D`), so real Monday-based weekly
  candles and variable-length months were counted as gaps and the whole series
  was discarded. The check now compares against calendar-aligned grids
  (`W-MON`/`W-SUN`, `MS`/`ME`) and picks the best fit. This removes the
  `OHLCV gap exceeds repair tolerance` and `Failed to fetch sufficient OHLCV
  ... on 1w/1M` errors seen at run time.
- Range fetch could fail with `No range-capable source` when it started before
  the provider finished constructing its fetcher (the session was open but the
  fetcher was still `None`). Both `fetch_ohlcv_data` and `fetch_ohlcv_range`
  now reinitialize when the fetcher is missing.

### Changed

- Removed unused dependency declarations (`web3`, its `eth-*` family,
  `pydantic`, `SQLAlchemy`, `alembic`); `SQLAlchemy` remains only as a
  transitive dependency of `optuna`.
- The container builds from `requirements.txt` and asserts `import ccxt` at
  build time, replacing the stale `requirements.lock`.
- Pinned GitHub Actions to commit SHAs with read-only token permissions.

## [6.0.0]

Initial tracked release baseline.
