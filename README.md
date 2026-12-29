# YujTrade

Long-term crypto trading-signal engine with Telegram delivery. Paper trading
is the default; live execution stays behind an explicit dry-run flag.

## Documentation

Start at the [documentation index](docs/index.md). It maps every
document to its type (tutorial, how-to, reference, explanation) and
to the project area it covers.

- First run, step by step: [Getting started](docs/getting-started.md)
- Package-by-package reference, scripts, tests, configuration keys:
  [Reference](docs/reference.md)
- Behavioral contracts and data flows: [Architecture](docs/architecture.md)
- Daily operation and troubleshooting: [Operations runbook](docs/runbook.md)
- Decisions: `docs/adr/` (ADR-0001 to ADR-0021)
- Writing rules for documents in this repository: the Documentation
  conventions section of [Presentation style](docs/presentation-style.md)
  and the writing rules in the [documentation index](docs/index.md)

## Architecture

```
Market Data -> Validation -> Indicators -> Scoring -> Signal -> MTF ->
Ranking -> Risk -> Portfolio -> Paper/Live -> PnL -> Calibration
```

Layer map:

| Path | Role |
|---|---|
| `domain/` | Pure decision logic, stdlib only (`outcome`, `sizing`, `levels`, `gates`, `types`, `signal_id`, `portfolio_risk`). No I/O, no dependencies on other layers. Import contract enforced by `tests/unit/test_architecture.py`. |
| `application/` | Orchestration over `domain` only (`decide.py`, `gate_config.py`, `snapshot.py`, `outcome_policy.py`, `outcome_message.py`, `outcome_ports.py`, `performance_report.py`, `exchange_policy.py`, `exchange_ports.py`, `learning_alerts.py`, `source_health_alerts.py`, `weekly_report.py`, `telegram_read_ports.py`). |
| `data/` | `MarketDataProvider`, `DataValidator`; `data/sources/` fetchers (binance, coingecko, yfinance, alphavantage, cryptopanic, coindesk, defillama, messari, news, marketindices, alternativeme) on `base_fetcher.py`. Plus `ohlcv_store.py`, `warehouse.py`, `source_health.py`, `intrabar_feed.py`. |
| `features/` | `feature_engineering.py`, `feature_store.py`; `features/indicators/` (factory, base, trend, momentum, volatility, volume, cycle, custom, all_indicators). |
| `modeling/` | `ModelManager`, model definitions (`models.py`), artifact registry (`artifacts.py`), validated JSON scalers (`scaler_io.py`), drift (`drift.py`), guarded promotion (`promotion.py`), continuous learner (`learner.py`), meta-label model (`meta_model.py`), optuna optimization (`optimization.py`). |
| `backtesting/` | Deterministic event-loop simulator (`simulator.py`, entry at next open, stop-first, gap-aware exits), `WalkForwardValidator` + `HoldoutGuard` (`walk_forward.py`), Monte Carlo (`montecarlo.py`), causal `historical_signals.py`. |
| `trading/` | Paper execution (`paper_trading.py`, `execution.py`, `orders.py`), risk (`risk_manager.py`, `margin.py`), correlation-aware portfolio risk (`portfolio_risk_service.py`), append-only paper ledger (`ledger.py`, unique `signal_id`). |
| `strategy/` | `signal_generator`, `multi_timeframe`, `signal_ranking` (`select_diversified`), `signal_tracker` (ML calibration lives here). |
| `analysis/` | `market_analyzer`, `correlation`, `scoring`, `portfolio_covariance` (Ledoit-Wolf covariance for the risk view). |
| `services/` | `trading_service.py` — `create_trading_stack()` is the only composition root. |
| `common/` | Shared models (`core.py`), `constants.py` (timeframes, symbols, `LONG_TERM_CONFIG`), cache, exceptions, utils. |
| `config/` | `settings.py` (`SecretsManager`, `ConfigManager`), `logger.py` (loguru). |
| `app/` | `telegram_bot.py` (TelegramBotHandler). |
| `utils/` | `background_manager`, `circuit_breaker`, `resource_manager`, `security` (`KeyEncryptor`), `scheduler_store`. |
| `scripts/` | Operator entry points (see Commands). |
| `tests/` | 2920 passed, 5 skipped, 20 deselected, 0 xfailed in the default gate, plus slow golden/holdout tests (`tests/golden/`). |

## Installation

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux (bash):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Verify the gate before anything else:

```bash
python -m pytest -m "not slow and not ml" -q
```

## Configuration

Create a `.env` file in the repo root (there is no `.env.example`; never
commit `.env`). Keys are read plaintext or as `ENCRYPTED_<KEY>` values
decrypted via `KeyEncryptor` (see `scripts/encrypt_keys.py`):

| Key | Purpose |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Telegram bot token (required to run) |
| `ADMIN_CHAT_ID` | Admin chat allowed to use `/paper` and control commands |
| `SECRET_ENCRYPTION_PASSWORD` | Password for `ENCRYPTED_*` values; also read from `/run/secrets/SECRET_ENCRYPTION_PASSWORD` in Docker |
| `REDIS_HOST` / `REDIS_PORT` / `REDIS_TOKEN` | Redis cache; unset token disables caching gracefully |
| `REDIS_SSL` / `REDIS_USERNAME` | `REDIS_SSL=true` selects `rediss://` (TLS); Redis Cloud ports that terminate plain RESP must use `false`. `REDIS_USERNAME` defaults to `default` |
| `REDIS_MAX_CONNECTIONS` / `REDIS_POOL_TIMEOUT` | Bounded pool size (default 10) and how long a cache operation waits for a free connection (default 10 s). Cache operations never raise |
| `REDIS_URL` | Full connection URL that overrides the assembled parts above |
| `CRYPTOPANIC_KEY`, `ALPHA_VANTAGE_KEY`, `COINGECKO_KEY`, `COINDESK_API_KEY`, `MESSARI_API_KEY` | Optional provider keys (features degrade without them) |
| `SENTRY_DSN` | Optional error reporting |

`ConfigManager.DEFAULT_CONFIG` (`config/settings.py`):

| Key | Default | Meaning |
|---|---|---|
| `symbols` / `timeframes` | from `symbols.txt` / `1h 4h 1d 1w 1M` | Universe |
| `signal_threshold` | `10` | Minimum score to emit a signal |
| `max_signals_per_timeframe` | `1` | Cap per timeframe per run |
| `enable_scheduled_analysis` | `false` | Scheduled loop off unless enabled |
| `schedule_hour` | `"*/1"` | `"*/N"` = every N hours, plain number = hour |
| `app_version` | `"6.0.5"` | App version |
| `model_data_limits` | `1h:2000, 4h:1500, 1d:1000, 1w:500, 1M:300` | Single contract for training AND prediction data windows |
| `model_prediction_limit` | `300` | Rows used for one prediction |
| `model_auto_train_on_predict` | `false` | Prediction never trains implicitly |
| `metrics_enabled` / `METRICS_PORT` | `false` / `9108` | Prometheus on `127.0.0.1:9108` when enabled |
| `scheduler_db_path` | `runs/scheduler.db` | SQLite job-run ledger |
| `execution_dry_run` | `true` | Read via `config_manager.get("execution_dry_run", True)`; keep `true` until a separately reviewed live deployment |
| `outcome_notifications_mode` | `"off"` | `off`, `shadow` (record without sending) or `live` (send to the admin) |
| `outcome_notifications_since` | `""` | ISO instant with timezone; required for every mode other than `off`, only the signals created at or after it are notified |
| `outcome_notification_kinds` | `["target", "stop", "expired"]` | The event kinds that are notified |
| `outcome_notification_timeframes` | `[]` | The timeframes that are notified; empty means every supported timeframe |
| `outcome_watch_interval_minutes` | `15` | How often the watch loop runs |
| `outcome_notification_max_attempts` | `3` | Delivery attempts before the notification is abandoned |
| `outcome_claim_ttl_seconds` | `300` | How long a claimed notification stays claimed before it can be claimed again |
| `outcome_watch_concurrency` | `4` | How many symbol and timeframe groups are observed at the same time |
| `paper_execution_enabled` | `true` | Kill switch for the `/paper` execution path |
| `paper_cost_model` | see below | Cost-model-v2 profile used by the paper engine, the report and the simulator |
| `feature_store_enabled` | `false` | Records the model input vector at prediction time |
| `feature_store_path` | `runs/feature_store.db` | SQLite file of the feature store |
| `feature_store_min_rows` | `500` | Minimum labelled rows before store-based training |
| `model_learning.training_source` | `"ohlcv"` | `"ohlcv"` or `"feature_store"` |
| `model_learning.alert_drift_cooldown_hours` | `24` | Minimum hours between drift alerts for one key |
| `portfolio_risk_mode` | `"off"` | Correlation-aware portfolio risk: `off`, `shadow` (log only) or `enforce` |
| `portfolio_corr_lookback_days` | `180` | Daily candles requested per symbol for the covariance |
| `portfolio_corr_min_overlap_days` | `60` | Common bars a symbol needs to stay in the risk view |
| `portfolio_cluster_corr_threshold` | `0.7` | Correlation that merges two symbols into one cluster |
| `max_cluster_exposure_pct` | `25.0` | Exposure cap for one correlation cluster |
| `max_daily_portfolio_vol_pct` | `2.5` | Daily portfolio volatility budget |
| `max_portfolio_cvar95_pct` | `4.0` | Historical CVaR95 cap for the book |
| `min_effective_bets` | `2.0` | Minimum effective bets after adding a candidate |
| `correlation_penalty_weight` | `0.5` | Ranking penalty weight for same-direction correlation |
| `risk_budget_bonus_weight` | `0.1` | Ranking bonus weight from the HRP risk budget |
| `min_portfolio_scale` | `0.25` | Smallest accepted scale factor in `enforce` |

The eleven portfolio-risk keys above are operator-only safety caps: they are
absent from `config/profile_schema.py`, so the Telegram profile cannot change
them, and they are validated on read (an out-of-range value raises
`ValueError` and the stack refuses to start). The mode ships `off`; see
`docs/runbook.md` section 19 for the shadow-then-enforce rollout and
`docs/adr/ADR-0014-portfolio-correlation-risk.md` for the decisions.

`paper_cost_model` (`version`, `maker_fee_rate`, `taker_fee_rate`,
`entry_liquidity`, `target_exit_liquidity`, `stop_exit_liquidity`,
`expiry_exit_liquidity`, `entry_slippage_rate`, `market_exit_slippage_rate`,
`target_exit_slippage_rate`, `funding_rate_per_period`,
`funding_period_hours`, `max_volume_participation`) defaults to a
venue-neutral `cost-model-v2` placeholder. The fee and the funding defaults
are placeholders; set the venue values before trusting the numbers (see
`docs/runbook.md`). `paper_fee_rate` and `paper_slippage_rate` still exist
and feed the legacy report profile.

Runtime overrides live in `config.json` (untracked, created at runtime).
Indicator weights live in `indicator_weights.json` (tracked).

Version numbering: `app_version` (currently `6.0.5`) is the version of the
code in `ConfigManager.DEFAULT_CONFIG`. Git tags are release labels for
published states (for example `v4.0.7` and `v4.1.0`); the two numbers move
independently, so a tag does not have to equal `app_version`.

## Signal outcome notifications

The bot can tell the administrator that a signal reached its take-profit,
its stop-loss or its expiry. The feature is **off by default**.

- `outcome_notifications_mode` decides what happens: `off` disables it
  completely, `shadow` records the events and the state transitions without
  sending anything, `live` sends the message to the admin chat.
- `outcome_notifications_since` is the lower bound. Every mode other than
  `off` needs it, and it must be an ISO instant with a timezone, for
  example `2026-10-20T00:00:00+00:00`. Only the signals created at or
  after that instant are notified, so a fresh installation cannot replay
  the whole history.
- The notification delay is the duration of the candle plus the watch
  interval: a target that is touched inside a one-hour candle is reported
  after the candle closes, and the watch loop then picks it up within
  `outcome_watch_interval_minutes`.
- The notification is **notify-only**. It never changes the outcome of a
  signal, never writes to the paper ledger and never changes the
  performance report.
- An invalid configuration disables the feature and is logged; it never
  stops the bot.

See `docs/runbook.md` for the daily checks and
`docs/adr/ADR-0010-signal-outcome-notifications.md` for the decisions.

## Commands

| Command | Flags | Notes |
|---|---|---|
| `python main.py` | none | Run the bot + scheduled loop; missing bot credentials exit with code 2 after cleanup |
| `python scripts/train_models.py` | `--dry-run`, `--warm-start`, `--data PATH`, `--symbol`, `--timeframe`, `--only-on-drift`, `--no-rollback-guard`, `--report PATH`, `--artifact-root PATH` | Train all models, all symbols x timeframes (network), or one symbol/timeframe from a local CSV; retrains legacy pickle-scalers to validated JSON |
| `python scripts/release_quarantine.py` | `--model-type`, `--symbol`, `--timeframe`, `--version` (all required), `--artifact-root` | Promote one verified artifact version and release only that key from `runs/quarantine.json` quarantine; any verification failure changes nothing |
| `python scripts/encrypt_keys.py` | none | Encrypt `.env` secrets to `ENCRYPTED_*` |
| `python scripts/run_holdout.py <csv>` | `--symbol`, `--timeframe`, `--state PATH` (default `runs/holdout_used.json`), `--out PATH`, `--confirm`, `--force-rerun`, `--with-ml` | Strategy-level protected holdout on a local CSV; writes a full metrics report; never fetches |
| `python scripts/run_walk_forward.py <csv>` | `--symbol`, `--timeframe`, `--folds`, `--min-train-fraction`, `--step` | Walk-forward validation report on a local CSV |
| `python scripts/run_trial_study.py` | `--study` (required), `--trials`, `--registry`, `--symbol`, `--timeframe`, `--model-type` | Run a named trial study; records trials in the trial registry |
| `python scripts/validate_study.py` | `--study` (required), `--registry`, `--pbo-splits` | Read-only validation statistics (DSR, PBO) for one study |
| `python scripts/generate_reports.py` | `--output PATH` (default `runs/environment-baseline.json`) | Environment report |
| `python scripts/generate_performance_report.py` | `--as-of`, `--output PATH` (default `runs/performance/performance-report.json`), `--ledger PATH` (default `runs/paper_ledger.db`) | Paper performance report JSON from the ledger |
| `python scripts/record_backtest.py` | none | Re-record the legacy backtest golden baseline (unchanged) |
| `python scripts/review_learning_artifacts.py` | `[artifact-root] [out]` | Read-only learning artifact review; exit `0` only when every current artifact verifies |
| `python scripts/compare_ledger_and_tracker.py` | `--ledger`, `--tracker`, `--snapshot`, `--since` | Compare ledger rows against tracker state over a window |
| `python scripts/exchange_shadow_report.py` | none | Shadow-soak report from live-ledger shadow rows |
| `python scripts/probe_exchanges.py` | none | Read-only public probe of every registry venue; places nothing |
| `python scripts/seed_exchange_env_names.py` | none | Add missing exchange secret names as empty entries in `.env` |
| `python scripts/extract_events.py` | `--currencies`, `--kind`, `--store` (default `runs/llm_events.db`) | Fetch news once and extract structured market events |
| `python scripts/train_meta_label.py` | `--symbol`, `--timeframe`, `--version` | Train meta-label artifacts from labelled feature-store rows |
| `python scripts/train_regime.py` | `--symbol`, `--timeframe`, `--bars`, `--version` | Train HMM regime artifacts |
| `python scripts/create_fixtures.py` | `--from-warehouse PATH` | Regenerate synthetic test fixtures (seeded) |
| `python tests/golden/record_signals.py` | none | Re-record signals golden baseline |
| `python -m pytest -m "not slow and not ml" -q` | — | Default gate (2920 passed, 5 skipped, 20 deselected, 0 xfailed) |
| `python -m pytest -m slow -q` | — | Determinism proof (byte-identical goldens) |
| `ruff check .` / `ruff format --check .` | — | Lint + format gates (must be zero) |
| `mypy domain` | — | Strict types on the pure core |

`/signals` is report-only. `/paper` is the explicit paper-execution command
and is restricted to the configured administrator. `/models` is an
administrator-only, read-only command listing registered model artifacts
(current version, version count, verification) with no file paths.
`/outcomes [n]` (administrator-only, read-only) lists the most recent
signal resolutions, `n` from 1 to 20 (default 10). `/digest`
(administrator-only) returns the daily digest text on demand without
sending or recording state. `/validation` (administrator-only,
read-only) shows the latest trial study summary. `/events [severity]`
(administrator-only, read-only) lists recent LLM events and the veto
map; it replies disabled while `llm_enabled` is false.

Model quarantine is an operator hold in `runs/quarantine.json`: a listed
`<model_type>:<symbol>:<timeframe>` key resolves to no current artifact,
never loads a legacy `models/` file, and cannot be promoted until released.
Training still stores new versions for a quarantined key but never promotes
or caches them as active. Release is deliberate and verified:
`scripts/release_quarantine.py` checks the target version's metadata and
file hashes, writes the `current.json` pointer atomically, and only then
removes that one key. See `docs/runbook.md` section 3.2.

`/start` also has a `⚙️ Profile` row for the administrator: exchange API keys,
data-provider keys, and the personalizable trading settings (risk, stop and
target, analysis and gates, paper costs, notifications, reporting). Every
default reproduces the previous behavior, so an empty profile changes nothing.
Secrets are encrypted one value at a time into the gitignored
`runs/profile_keys.enc.json` and never reach `config.json`, the logs, or the
chat. Operator-only settings stay out of the menu; see the Profile section of
`docs/runbook.md` and `docs/adr/ADR-0013-user-profile.md`.

## Paper trading and risk

Default mode is paper via `TradingService.execute_signal(signal, mode="paper")`,
which `/paper` calls. `/paper` first runs `TradingService.run_paper_candidates`,
which applies the same candidate selection as full analysis (ranking,
portfolio ranking, meta-label ranking, event veto, per-timeframe and global
caps) and then executes every selected candidate. The path is paper-only:
`/paper` never reaches the
exchange layer, `paper_execution_enabled` (default `true`) is the kill switch,
and the open positions are persisted in the append-only
`paper_positions_opened` / `paper_positions_closed` tables so they survive a
restart and close through the shared resolver on a time-range candle fetch.
Risk model: fixed fractional + volatility cap + Kelly ceiling, portfolio
exposure limits, daily/weekly/drawdown halts (`LONG_TERM_CONFIG` in
`common/constants.py`: per-timeframe `min_confidence_threshold`, `min_risk_reward_ratio`
2.8, `max_signals_per_run` 3). Before every sizing, `TradingService.size_signal`
rebuilds the loss state from ledger closes and equity snapshots; the ledger
records an equity snapshot after each fill and each resolved close.

## Portfolio correlation risk (ships `off`)

On top of the per-trade checks, the engine can measure the book as one
portfolio. `analysis/portfolio_covariance.py` builds a `PortfolioRiskView`
(daily log returns on inner-joined timestamps, Ledoit-Wolf covariance) from the
existing `1d` OHLCV path, `domain/portfolio_risk.py` computes clusters, the
HRP risk budget, book volatility, CVaR95 and effective bets, and
`trading/portfolio_risk_service.py` applies them after `RiskManager.evaluate`.

- `portfolio_risk_mode = off` (the default) is byte-identical to the previous
  release: every emitted signal and every size is unchanged.
- `shadow` logs `portfolio_risk_shadow` — the scale `k`, the binding check and
  `would_reject` — and changes nothing.
- `enforce` scales the entry by `k` or refuses it with `portfolio:<check>`
  (`halt`, `cluster`, `vol`, `cvar`, `effective_bets`, `min_scale`,
  `corr_unavailable`). It never closes a position, never hedges and never
  routes an order.
- Ranking gains `SignalRanking.select_diversified`: candidates are re-ordered by
  score times a same-direction correlation penalty times a risk-budget bonus
  against the HRP reference. The per-timeframe cap and `max_signals_per_run`
  stay unchanged.

Operator guide: `docs/runbook.md` section 19. Decisions:
`docs/adr/ADR-0014-portfolio-correlation-risk.md`.

## Feature store and continuous learning

`feature_store_enabled` (default `false`) records the exact model input
vector at prediction time and labels it with the next closed candle. The
reconciliation cycle labels pending vectors for each pending symbol and
timeframe from closed candles; a failure is logged and does not stop the
cycle. The learner can train from the store (`model_learning.training_source =
"feature_store"`) once the store holds `feature_store_min_rows` labelled rows
with the current artifact's feature list; otherwise it trains from the OHLCV
frame. Learning outcomes and feature-drift notices go to the administrator
through `application/learning_alerts.py`. `model_learning.enabled` stays
`false` in the committed defaults; see `docs/runbook.md` for the local
enablement gate.

## Quality gates

`build_gate_config` (`application/gate_config.py`) builds the single gate
used by both the generator and the service. Rejected signals return `None`;
invalid stop/target geometry is rejected before the quality checks.

| Key | Source | Meaning |
|---|---|---|
| `min_confidence_threshold` | `LONG_TERM_CONFIG` per timeframe (1h: 82, 4h: 78, 1d: 72, 1w: 68, 1M: 65) | Minimum 0-100 confidence |
| `min_trend_strength` | `LONG_TERM_CONFIG` (`MODERATE`) | Minimum trend strength rank |
| `min_volume_surge` | `LONG_TERM_CONFIG` (1.4) | Minimum volume ratio |

Threshold values are frozen: shape data to pass them, never lower them.

## Backtest

`EventDrivenSimulator` (`backtesting/simulator.py`) resolves every exit through
`domain.outcome.resolve_outcome` — the same function the live path uses
(parity covered by `tests/unit/trading/test_ledger_parity.py`).
`WalkForwardValidator.split` validates across chronological windows with purge
(`label_horizon`) and embargo (`max(warmup_bars, sequence_length)`); the final
15% is guarded by `HoldoutGuard` and runnable only via `scripts/run_holdout.py
--confirm`. The single-use BTC/USDT `1d` holdout from 1051 stored candles ran
once on 2026-12-25 (`with_ml=false`, ML not evaluated; see
`docs/open_issues.md`). Golden baselines live in `tests/golden/`. In `/health`,
`Sources: X/Y healthy (U untested)` counts never-probed sources as untested,
not healthy.

## Metrics and security

`common.metrics` exposes Prometheus counters (signals, orders, equity,
exposure) and falls back to no-op when `prometheus_client` is absent. Serve
with `metrics_enabled=true` (`127.0.0.1:9108`).

Encryption password loads only from `/run/secrets/SECRET_ENCRYPTION_PASSWORD`
or the `SECRET_ENCRYPTION_PASSWORD` environment variable. Rotate by replacing
that value and re-running `scripts/encrypt_keys.py`. Never commit `.env`,
`secret.salt`, `*.db`, `*.pkl`, `*.keras`, `calibration.json`,
`signal_history.json`, or anything under `runs/`, `artifacts/`, `models/`.

## Deployment

`Dockerfile` (pinned `python:3.13-slim-bookworm`, non-root `appuser`,
`HEALTHCHECK` via `scripts/docker_healthcheck.py`) installs the pinned
`requirements.txt` and asserts `import ccxt` at build time. CI
(`.github/workflows/ci.yml`) runs ruff, ruff format check, mypy on `domain`,
the default test gate, a `domain` coverage gate (>=90%), and a Docker build.

Run it with Docker Compose (`docker compose up --build`) or Podman
(`podman compose up --build`): the single `bot` service builds the
Dockerfile, reads the optional gitignored `.env` (`required: false`, no
secret values in the compose file), mounts `./runs`, `./artifacts` and
`./logs`, and restarts `unless-stopped`. Validate the file without
starting anything with `docker compose config` (or
`podman compose config`). Default-off capabilities
(`portfolio_risk_mode`, `event_veto_mode`, `meta_label_mode`, …) stay off
until their shadow soak passes; the activation order and rollback keys
are in `docs/rollout-plan.md`, and portfolio decisions/view builds are
counted in `yujtrade_portfolio_decisions_total` /
`yujtrade_portfolio_view_builds_total` when `metrics_enabled=true`.

`requirements.lock` (4964 lines, 156 pinned packages) is the hash-locked
Linux resolution of `requirements.txt`; the direct pins in
`requirements.txt` all match it exactly. Regenerate it on Linux only —
never from Windows, whose wheels differ (for example `nvidia-nccl-cu13`
has no Windows distribution, so a Windows
`pip install --dry-run --require-hashes` fails there by design). Verify a
lock change by building the Linux image
(`podman build`/`docker build`), which installs the lock with
`--require-hashes` and runs `python -c "import ccxt"`; the Dockerfile
already does both.

## Troubleshooting

| Symptom | Check |
|---|---|
| No signals | `last_errors` via `/health`; thin data yields `mtf_data_missing` rejections by design |
| Redis missing | Caching disables automatically; bot keeps running |
| ML missing/untrained | Pipeline continues without ML scores; predict returns `model_unavailable`, never trains implicitly |
| Stale paper positions | `snapshot_equity` marks positions `stale` when the caller supplies no mark price; equity values them at entry price and logs a warning. Snapshots written before the equity-formula fix are too low and unreliable |
| Golden mismatch | Fixtures are synthetic (`scripts/create_fixtures.py`, seed 42); re-record only with real warehouse data (see `docs/open_issues.md`) |
