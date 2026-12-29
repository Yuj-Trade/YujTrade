# Operations runbook

## 1. Pre-deployment gate

```bash
ruff check . && ruff format --check .
mypy domain
python -m pytest -m "not slow and not ml" -q
python -m pytest -m "not slow and not ml" -q --cov=domain --cov-fail-under=90
git status --porcelain   # must be empty
```

## 2. Secrets

- Create `.env` in the repo root (never commit it). Required: `TELEGRAM_BOT_TOKEN`,
  `ADMIN_CHAT_ID`. Optional providers degrade gracefully when absent.
- `SECRET_ENCRYPTION_PASSWORD` is read from `/run/secrets/SECRET_ENCRYPTION_PASSWORD`
  first, then the environment. The legacy name `ENCRYPTION_PASSWORD` is not
  read: when only it is set, startup logs one error naming both variables;
  migrate by renaming the variable to `SECRET_ENCRYPTION_PASSWORD` (and
  re-encrypting with `scripts/encrypt_keys.py` if the value changed).
  Rotation procedure:
  1. Set the new password in the secret store (or env).
  2. Run `python scripts/encrypt_keys.py` to re-encrypt `.env` values.
  3. Restart the bot; watch for `Failed to create encryptor` in logs — it means
     the mounted secret and `.env` values disagree.
- Back up `secret.salt` together with `.env`: the salt is the only way to
  decrypt `ENCRYPTED_*` values and the profile key store. When encrypted
  material exists and the salt file is missing, the bot refuses to start
  (exit code 2) instead of generating a new salt — restore the original
  salt from backup. With no encrypted material anywhere, a fresh salt is
  created as before.
- Denylist (never commit): `.env`, `secret.salt`, `*.db`, `*.pkl`, `*.keras`,
  `calibration.json`, `signal_history.json`, `runs/`, `artifacts/`, `models/`.
- Provider behavior keys added by the 2026-10-22 app.log remediation. The keys
  below live in `ConfigManager.DEFAULT_CONFIG` and are overridden in the
  untracked `config.json`:
  - `coingecko_api_tier` (default `"demo"`): `demo` uses the public host
    `api.coingecko.com` with the key sent as the `x_cg_demo_api_key` query
    parameter; `pro` uses `pro-api.coingecko.com` with the `x-cg-pro-api-key`
    header. Any other value raises `ConfigurationError` at construction.
  - `messari_asset_slugs` is not a live key. It is absent from
    `DEFAULT_CONFIG` and no code reads it (checked against
    `data/sources/messari_fetcher.py`); setting it has no effect. The
    fetcher enables and disables on `messari_enabled` only. See
    `docs/open_issues.md`.
  - `coindesk_news_enabled` (default `False`): CoinDesk news is skipped entirely
    unless this is `true`. `api.coindesk.com` does not resolve.

## 3. Training and prediction contract

- Train explicitly: `python scripts/train_models.py` (network access; all
  configured symbols x timeframes).
- Prediction never trains implicitly (`model_auto_train_on_predict=false`).
  A missing or untrained artifact yields the explicit `model_unavailable`
  event and the ML score component degrades to zero — the analysis continues.
- Model data windows come only from `ConfigManager` (`model_data_limits`,
  `model_prediction_limit`).
- Scalers persist as validated `scaler.json` (no pickle). Artifacts written
  before this change (legacy `scaler_*.pkl`) never load: retrain every model
  with `python scripts/train_models.py` before expecting predictions.
- Training writes to a staging directory and the artifact registry copies the
  staged files into the new version. The promoted version is never rewritten
  in place, so its recorded hashes stay valid.

### 3.1 Drift check (no training, no network)

```bash
python scripts/train_models.py --dry-run --data tests/fixtures/drift_stable_1h.csv \
  --symbol BTC/USDT --timeframe 1h --report runs/drift_report.json
```

- Exit code `0` = no drift, `2` = drift detected, `1` = failure.
- `--data` points the run at a local CSV; without it the check needs network
  access. The CI job uses committed fixtures only.
- A feature whose window holds fewer than `drift_min_window` effective
  samples is reported as `insufficient_data` and never counted as drift.
- The live window is timeframe-aware (`drift_live_windows` in
  `ConfigManager`); the family-wise error rate is `drift_alpha`.

### 3.2 Guarded retraining

```bash
python scripts/train_models.py --report runs/training_report.json
python scripts/train_models.py --warm-start --only-on-drift
```

- Every retrained candidate is compared against the currently promoted model.
  A candidate that loses directional accuracy or degrades RMSE beyond the
  configured bound is **not** promoted; the promoted pointer and its files
  stay exactly as they were, and the rejected version is kept for forensics.
- `--warm-start` continues from the promoted artifact (weights and scaler).
  The scaler is never refitted on that path, because a continued model must
  see the feature space it was trained in.
- `--no-rollback-guard` promotes without the comparison. Use it only for an
  operator-driven recovery; the run logs a warning.
- `--artifact-root` writes a separate artifact tree (useful for a rehearsal
  that must not touch the live pointer).

#### Model quarantine and release

`runs/quarantine.json` lists quarantined model keys as
`<model_type>:<symbol>:<timeframe>` entries under `"keys"`. A quarantined key
resolves to no current artifact: prediction reports `model_unavailable`, no
legacy `models/` file is loaded for it, training still stores the new version
but never promotes it or caches it as active, and `promote_version` raises
`ValueError`. An unreadable quarantine file fails closed the same way for
every key. Quarantine is an operator hold placed after an incident (for
example the INC-1 keys); releasing a key means a verified version is promoted
first and only then is that one key removed from the list.

Release one key only after retraining and verifying the target version:

```bash
python scripts/release_quarantine.py --model-type xgboost --symbol BTC/USDT \
  --timeframe 1d --version 20261222T000000000000Z
```

- The script verifies the version's metadata (all required keys) and every
  `files_sha256` entry before changing anything. Any failure — unreadable
  quarantine file, key not quarantined, missing version, missing metadata,
  or a hash mismatch — exits non-zero and leaves the pointer and the
  quarantine file byte-identical.
- On success it writes `current.json` atomically (temporary file in the same
  directory plus rename), then rewrites `quarantine.json` atomically without
  the released key. Other quarantined keys are untouched.
- `--artifact-root` (default `artifacts`) selects the registry root; the
  quarantine path is derived as `<artifact-root>/../runs/quarantine.json`,
  matching `ArtifactRegistry`.

#### Legacy regime and meta-label artifact retraining

Operator action; not executed by this run. Use only when a load rejects a
legacy artifact:

- Regime: an artifact whose sidecar lacks usable
  `observation_mean`/`observation_deviation` values (missing, partial,
  non-finite, or a zero deviation) is rejected at load and HMM states fall
  back to unknown. Retrain with `scripts/train_regime.py`, whose flags are
  `--symbol` (default: the configured universe), `--timeframe` (default
  `1d` in the run), `--bars` (default `400`), and `--version` (default:
  generated). Example:

  ```bash
  python scripts/train_regime.py --symbol BTC/USDT --timeframe 1d --bars 400
  ```

- Meta-label: an artifact without a (non-empty) `store_feature_set_hash`
  raises `meta-label artifact lacks store_feature_set_hash; retrain` at
  load. Retrain from labeled feature-store rows with
  `scripts/train_meta_label.py`, whose flags are `--symbol` (default: the
  configured universe), `--timeframe`, `--min-samples` (default `0`, the
  configured `meta_label_min_samples` applies), and `--version` (default:
  generated). Example:

  ```bash
  python scripts/train_meta_label.py --symbol BTC/USDT --timeframe 1h
  ```

### 3.3 Walk-forward validation

```bash
python scripts/run_walk_forward.py tests/fixtures/walk_forward_1h.csv \
  --symbol BTC/USDT --timeframe 1h --folds 4 --out runs/walk_forward_report.json
```

- The report carries per-fold hygiene, per-fold metrics, a `metrics_hash` for
  run-over-run comparison and a `leakage_flags` counter that must be `0`.
- The command exits non-zero on any leakage flag or non-finite metric.
- Real-data walk-forward runs stay user-side; the committed fixture proves the
  harness, not the strategy.

## 4. Golden baselines

Fixture-only, no network:

```bash
python tests/golden/record_signals.py
python scripts/record_backtest.py
```

Both files must be byte-identical across consecutive runs. Proof:

```bash
python -m pytest -m slow -q
```

Current fixtures are deterministic (fixed end date, seeded `default_rng`,
regime-shaped trends) and the golden baselines are non-trivial (51 signals,
15 trades). Re-recording with real warehouse data stays user-side.

## 5. Protected holdout protocol

The final 15% of data is evaluation-only. It never participates in fitting or
optimization, and it is not exercised by routine tests.

```bash
python scripts/run_holdout.py tests/fixtures/ohlcv_1h.csv --confirm
python scripts/run_holdout.py data.csv --symbol BTC/USDT --timeframe 1h --confirm --out runs/manual/holdout_report.json
```

- Without `--confirm`: rejected (`PermissionError`).
- `--timeframe` defaults to `1h` and must be set explicitly (for example
  `1d`) to match the CSV timeframe.
- `HoldoutGuard.consume()` records the holdout slice hash in
  `runs/holdout_used.json` before signals and simulation run, so even a
  failed run consumes that slice; never tune and rerun (`--force-rerun`
  is forbidden in validation runs).
- In the `holdout-v2` report the top-level `"return"` field equals
  `"buy_and_hold_return"`, while strategy equity performance is
  `final_equity` against `equity_start` and `metrics_v2` holds the
  closed-trade statistics. `scripts/run_holdout.py` disables the data
  freshness check for historical CSVs on import.
- A second run with the same data hash is rejected unless `--force-rerun` is
  passed. State lives in `runs/holdout_used.json` (`--state` overrides it).
- The report (`--out`, default `runs/<run_id>/holdout_report.json`) holds
  rows, data/config hashes, trades count, win rate, profit factor, max
  drawdown, Sharpe, final equity, buy-and-hold return, rejection counts, a
  bootstrap confidence interval, git commit and evaluation time.
- `--with-ml` is refused unless every current ML artifact's `data_end`
  predates the holdout window (no-leak rule).
- Refresh the environment report after a holdout:
  `python scripts/generate_reports.py`.

## 6. Startup contract

Missing `TELEGRAM_BOT_TOKEN` or `ADMIN_CHAT_ID` ends the run with exit code
2 after cleanup. The bot never idles silently with credentials absent.

## 7. Metrics and logs

- Metrics: set `metrics_enabled=true` to serve Prometheus on `127.0.0.1:9108`
  (`METRICS_PORT` overrides the port).
- Portfolio risk metrics (recorded only while `metrics_enabled=true`):
  `yujtrade_portfolio_decisions_total{decision="ok|rejected|corr_unavailable|shadow"}`
  counts sizing decisions in `size_signal_for`, and
  `yujtrade_portfolio_view_builds_total{status="ok|unavailable"}` counts
  portfolio-view builds. With the default `metrics_enabled=false` both
  counters stay untouched (registry unchanged) and behavior is identical.
- Set `SENTRY_DSN` to enable Sentry, otherwise no-op.
- Structured logs: `LOG_FORMAT=json`. Loguru writes stdout (INFO) and
  `logs/app.log` (DEBUG, 10 MB rotation, 7-day retention).

## 8. Scheduler recovery

`SchedulerStore` (`runs/scheduler.db`, configurable via `scheduler_db_path`)
records `finished_at` per job. On restart, `is_due()` compares the stored
timestamp against `now`: a missed interval runs immediately (catch-up), it is
never skipped silently. If the DB is deleted, every job is treated as never
run and the next cycle executes on schedule. No manual recovery step exists —
verify via `/health` that the loop resumed.

`PaperLedger` and `SchedulerStore` open one connection per method call
(WAL, 30 s busy timeout, schema-once per instance). A shared
long-lived connection was attempted in third-pass S7 and reverted:
aiosqlite worker threads are non-daemon, so any instance that is not
explicitly closed keeps the process alive at exit after its event loop
has closed. If the test process ever appears finished but does not exit,
look for an unclosed ledger/scheduler instance first.

## 9. Runbook

- Run the bot: `python main.py`. Paper execution is the default.
- Or with the compose file in the repo root: `docker compose up --build`
  (Podman: `podman compose up --build`). The `bot` service reads the
  optional `.env` and mounts `./runs`, `./artifacts`, `./logs`;
  `docker compose config` validates the file without starting it.
- Use `/signals` for reporting and `/paper` for an explicit paper order
  (admin only).
- Keep `execution_dry_run=true` until a separately reviewed live deployment.

## 10. Paper performance report

### Reading the report

- In Telegram: `/performance` (admin only). It shows the tracker summary
  plus the trade count, the status, the profit factor, the expectancy,
  the total return, the maximum drawdown, the Sharpe and Sortino ratios,
  the `no_data` count and the first eight characters of the `data_hash`.
- As a file:
  `python scripts/generate_performance_report.py --as-of 2026-10-20T12:00:00+00:00`
  writes `runs/performance/performance-report.json` and prints the
  `data_hash`. The same data and configuration always produce the same
  hash; a changed hash means the data or a parameter changed.
- The full definitions and the arithmetic: `docs/performance-worked-example.md`
  and `docs/adr/ADR-0009-performance-metrics.md`.
- The report `coverage` block carries `duration_source`: for `1M` records
  it is `timestamps` when at least two monthly timestamps are present
  (per-candle durations are the actual month lengths, with the last candle
  reusing the previous duration) or `fixed_fallback` otherwise; for other
  timeframes it is `fixed`. The fixed `1M` constant itself is unchanged.

### Configuration keys

| Key | Default | Meaning |
|---|---|---|
| `performance_ledger_enabled` | `false` | write every resolution to the ledger |
| `paper_fee_rate` | `0.001` | fee rate of the paper engine and of the report cost |
| `paper_slippage_rate` | `0.0005` | slippage rate of the paper engine and of the report cost |
| `performance_rf_annual` | `0` | annual risk-free rate of the Sharpe and Sortino ratios |
| `performance_periods_per_year` | `365` | annualisation factor |
| `performance_min_trades_for_ratios` | `30` | below this the status is `insufficient_sample` |
| `risk_per_trade_pct` | `1.0` | fixed fraction risked per trade |
| `initial_cash` | `10000.0` | starting equity of the report |

The keys live in `ConfigManager.DEFAULT_CONFIG`. `performance_ledger_enabled`
stays `false` in the committed defaults and is set to `true` in the local
`config.json` **at soak start** (owner approval), before the first daily
check, together with `enable_scheduled_analysis=true` so signals are
produced on schedule. Turning the ledger on only after the soak leaves
zero ledger rows for the window.

### Daily controls

1. Check `/health` and the reconciliation log line
   `Reconciled N expired pending signal(s).`
2. Check the `no_data` ratio in the report. Above 5 % the reconciliation
   cadence is too coarse for the expiry window: the resolver asks for
   `ceil(expiry / candle_duration) + 2` candles and marks the rest
   `no_data`.
3. Compare the ledger and the tracker with
   `python scripts/compare_ledger_and_tracker.py`. The number of new
   tracker resolutions must equal the number of new ledger rows plus the
   recorded `no_data` rows: the script requires the tracker's resolved
   count to equal the ledger's priced rows and the tracker's `no_data`
   count to equal the ledger's `no_data` rows. Pass `--since <ISO-8601>`
   to restrict both sides to the soak window; the row-count snapshot in
   `runs/performance/ledger_row_count.json` always stores the full ledger
   count and advances only after a passing run. Priced and `no_data`
   `signal_id` sets must also match between ledger and tracker; if nothing
   resolved in the window the script prints `no evidence` and exits
   non-zero. The acceptance checklist is `docs/soak-checklist.md`.
4. The ledger is append-only: `UPDATE` and `DELETE` on
   `signal_resolutions` raise. Never prune it, and never delete the
   database to "clean up"; a deletion destroys the audit trail.
5. Two runs of the report script over the same data must print the same
   `data_hash`.

## 11. Signal outcome notifications

### The job in the scheduler store

The watch loop records its runs in `runs/scheduler.db` under the job name
`outcome_watch`, next to the `scheduled_analysis` job. The row holds the
scheduled, the started and the finished instant, the status (`success` or
`failed`) and the error text. A `failed` row means the tick raised; the
notification state of the affected signals is untouched, so the next tick
retries them.

### The notification states

The state of a signal lives in `signal_history.json`, in the details of the
signal.

| State | Meaning |
|---|---|
| `pending` | the event is recorded and the message was not delivered yet |
| `claimed` | a delivery is in flight; the claim expires after `outcome_claim_ttl_seconds` |
| `sent` | the message was delivered |
| `shadowed` | the event was recorded but the mode is `shadow`, so nothing was sent |
| `suppressed` | the event does not match the configured kinds, timeframes or lower bound |
| `abandoned` | the delivery failed permanently or the attempt limit was reached |

A `pending` or `claimed` entry is protected: the pruning and the rotation
never remove it. A terminal entry can be pruned after the TTL and can be
rotated away.

### Checking one signal

```bash
python -c "import json;d=json.load(open('signal_history.json'));\
print(json.dumps(d['<signal_id>'], indent=2))"
```

The details carry `outcome_event`, `outcome_event_at`,
`outcome_event_price`, `notification_state`, `notification_attempts` and,
while the delivery is in flight, `notification_claimed_at`.

### Rollback

1. Set `outcome_notifications_mode` to `off` in `config.json`.
2. Restart the bot: `python main.py`.
3. The watch loop no longer starts, so no message is sent. The state stays
   in `signal_history.json` and no migration is needed.
4. A `pending` notification is delivered again at the next activation,
   unless a new `outcome_notifications_since` excludes it.

### Troubleshooting

| Symptom | Action |
|---|---|
| No notification arrives | check the mode, the `outcome_notifications_since` bound and the `notification_state` of the signal; the notification delay is the candle duration plus the watch interval |
| `Outcome notifications disabled` in the log | the configuration is invalid; the feature is off until it is fixed |
| `outcome_watch` job is `failed` | read the error column of the row in `runs/scheduler.db` |
| A message arrives twice | at-least-once delivery: the process died between the send and the completion, the claim TTL bounds the window |
| A signal stays `pending` | the delivery keeps failing; the attempts counter shows the progress and the notification is abandoned at the limit |

## 12. Exchange connectivity

Exchange connectivity is disabled by default. `exchange_enabled` is empty,
`exchange_sandbox` is true, `exchange_shadow_mode` is true and
`exchange_live_enabled` is false in `ConfigManager.DEFAULT_CONFIG`. Nothing in
this section is executed by the agent; the steps marked **operator** run on the
operator machine, with network access to the venues.

See `docs/adr/ADR-0011-exchange-connectivity.md` for the venue registry
decisions and `docs/adr/ADR-0012-exchange-access-profiles.md` for the access
profiles. The outstanding operator work is tracked in
`docs/operator_pending.md`.

### 12.1 Secret names

The repository `.env` carries the exchange key names with empty values. Only
the names are tracked in this document; values are never written here.

Live names: `<PREFIX>_API_KEY`, `<PREFIX>_API_SECRET`, and
`<PREFIX>_API_PASSPHRASE` when the venue needs a passphrase.

Sandbox names: `<PREFIX>_SANDBOX_API_KEY`, `<PREFIX>_SANDBOX_API_SECRET`, and
`<PREFIX>_SANDBOX_API_PASSPHRASE` when the venue needs a passphrase.

`<PREFIX>` is the upper-case `exchange_id` (`BINANCE`, `LBANK`, `CRYPTOCOM`,
`OURBIT`, ...). `python -c "from trading.exchanges.registry import
all_secret_names; print('\n'.join(all_secret_names()))"` prints the full list.

The names can be seeded into `.env` with empty values:

```text
python scripts/seed_exchange_env_names.py
```

The script appends only missing names, never rewrites an existing line, and
never writes a value. Running it twice changes nothing.

`trading/exchanges/credentials.py` reads only `ENCRYPTED_<NAME>`. A plaintext
value in `.env` makes the credentials unavailable and is reported by name only;
it never silently works and its value never reaches a log.

### 12.2 Startup order

1. **operator** Fill the sandbox or read-only key values in `.env`, then run
   `python scripts/encrypt_keys.py`. The script replaces each plaintext line
   with `ENCRYPTED_<NAME>`.
2. **operator** Run the read-only probe on the operator machine:
   `python scripts/probe_exchanges.py`. It writes `runs/exchange_probe.json`
   and never sends an order. Record the result in
   `docs/exchange_probe_results.md`.
3. **operator** Verify key permissions. When the venue documents a permission
   endpoint, the check runs automatically before a live submission; otherwise
   the human attestation is the only evidence.
4. **operator** Fill `exchange_attested_keys` in `config.json` with the venues
   whose keys were confirmed to carry no withdrawal right.
5. **operator** Enable the venue in `exchange_enabled` and keep
   `exchange_shadow_mode` true. Run the 14-day shadow soak (section 12.6).
6. **operator** Only after the soak passes, set `exchange_shadow_mode` false,
   fill `exchange_live_review_id` with the accepted ADR id, set
   `exchange_sandbox` false, set `execution_dry_run` false and set
   `exchange_live_enabled` true. The live mode additionally needs the
   one-time code the bot issues on the first execution request.

### 12.2b Reconciliation

`main.py` runs one reconciliation pass before polling starts and then one
pass every `exchange_reconcile_interval_seconds` (default 60). A pass reads
every non-terminal row, prefers the stored venue order id, falls back to the
client order id only for a venue whose limit is verified, and never re-sends.
While the first pass has not succeeded, sandbox and live submissions are
refused with `reconciliation_pending`; shadow rows are unaffected.

### 12.3 Emergency stop
1. Send `/exchange_halt` to halt every venue, or `/exchange_halt <exchange_id>`
   to halt one venue. The control row `halted=1` (global) or
   `halted:<exchange_id>` (per venue) refuses every new submission for that
   scope, including shadow rows. A global halt blocks every venue; a per-venue
   halt blocks only that venue.
2. Cancel an open order with `/exchange_cancel <exchange_id> <client_order_id>`.
   Cancellation is always explicit and admin-only; the halt does not cancel
   anything by itself. Cancellation is still allowed while halted.
3. Run `/exchange_status <client_order_id>` for every row in `pending_submit`
   or `unknown`.
4. Any `unknown` row is a manual decision. Reconciliation reads the venue and
   never re-sends.
5. Resume with `/exchange_resume` (all venues) or `/exchange_resume <exchange_id>`
   (one venue) only after every unresolved row is closed. Resuming one venue
   does not lift a global halt.

### 12.4 Key rotation

Every 90 days, or immediately after an incident:

1. Create the new key at the venue.
2. Revoke the old key at the venue.
3. Replace the value in `.env`, then run `python scripts/encrypt_keys.py`.
4. Restart the bot and repeat the attestation step: update
   `exchange_attested_keys` in `config.json`.

### 12.4b Known limitations

- Every ledger method opens its own connection. Fine at the current volume;
  a pooled connection is a future change. (G-23)
- A persistent venue read failure escalates a `pending_submit` or `submitted`
  row to `unknown` after `exchange_unknown_after_seconds`, with one admin
  notice. An `open` or `partially_filled` row is left untouched. (I-01, fixed)
- Reconciliation tracks each venue separately; one unhealthy venue does not
  block the others. (M-02, fixed)
- Balance and fee reconciliation against the venue is not implemented. The
  ledger records orders and reads the fee from the order response; it does not
  compare the ledger fills against the venue balance or fee report. Open
  decision: the operator must define the comparison baseline (starting balance
  or change report). (I-03, open)
- The client order id is not confirmed for any venue
  (`client_id_supported` is `False` everywhere). If a submission times out and
  no venue id was captured, the order only becomes `unknown` over time; there is
  no other way to find it. Fail-closed. Operator must verify each venue's
  official documentation before this is turned on. (I-04, open)
- LBank never reaches live: the key-permission rule for
  `supplement/api_Restrictions` is not defined, so the check returns
  `lbank_rule_not_defined`. (I-05)
- Ourbit stays blocked until official API documentation exists; the factory
  raises `OurbitNotReady` and no request leaves the process. (I-06)
- The sizing reference price is the signal entry for exchanges but the last
  candle close for the paper path. Open decision: which reference is correct.
  (L-05, open)
- `/exchange_execute` re-runs the analysis; a signal id that is no longer in a
  fresh analysis is answered with `not found`. Open decision: whether sending an
  older signal should be allowed. (L-06, open)
- Sandbox expectations are `None` for most venues; the probe must run on the
  operator machine. (I-07, open)

### 12.5 Backups

- `secret.salt` must be kept offline, outside the repository and outside this
  machine. If it is lost, every `ENCRYPTED_` value is undecryptable and every
  key must be entered again. Losing it does not expose a value; it destroys
  access.
- `runs/live_ledger.db` is copied daily. Run `PRAGMA wal_checkpoint(TRUNCATE)`
  before the copy so the WAL is folded into the main file, then copy the
  `.db` file.

### 12.6 Shadow soak

The soak runs for 14 days with `exchange_shadow_mode` true and
`exchange_enabled` set to the venue. Each signal is recorded as a `shadow` row
and no order is placed. Generate the report with
`python scripts/exchange_shadow_report.py`.

Exit criteria, from `ADR-0011`:

- zero `exchange_not_ready` rows;
- zero `key_not_attested` rows;
- no price deviation outside `exchange_max_price_deviation_pct`;
- no unexplained `unknown` row.

### 12.7 Live activation checklist

All seven conditions below must hold before the live mode is returned by the
gate. They are configuration, not code:

1. `execution_dry_run` is `false`.
2. `exchange_sandbox` is `false`.
3. `exchange_live_enabled` is `true`.
4. `exchange_live_review_id` names an ADR file on disk whose `Status:` line
   says `accepted` (today: `ADR-0011`).
5. The venue id is present in `exchange_attested_keys`.
6. The key permission check passes, or the venue has no permission endpoint and
   the attestation covers it. LBank never passes (`lbank_rule_not_defined`).
7. `exchange_access_profile` matches the venue scope.

Manual order for the operator:

1. Confirm the shadow soak exit criteria of section 12.6.
2. Set the six live values in `config.json` (never in a tracked file).
3. Restart `python main.py` and send `/exchanges` to confirm the venue reads
   `enabled`, `allowed` and `ready`.
4. Run `/exchange_execute <venue> <signal_id>`. The bot places nothing and
   replies with a one-time code valid for 60 seconds.
5. Repeat the same command with the code:
   `/exchange_execute <venue> <signal_id> <code>`. The code is checked before
   the risk checks and consumed only after they pass, so a rejected order does
   not burn the code. A code that already placed an order is refused.
6. Watch `/exchange_status <client_order_id>` for the row, and
   `/exchange_halt` if anything looks wrong.

### 12.8 Terms of use and account

This section records the operator statement; it is not a finding of the
application.

> Pending. The operator has not declared this in writing.

The application does not verify the operator's identity, residence, or the
sanction regime that applies to an account, and it implements no proxy, VPN, IP
rotation or header workaround. Matching an account to a venue's terms of use
and to applicable sanctions is the operator's responsibility. The `iran`
profile selects the reachable venue set (`lbank`, `ourbit`); it does not
assert that an account is eligible.

### 12.9 Exchange configuration reference

Every key below is a `config.json` key read by `config/settings.py`. The
default is the value in `ConfigManager.DEFAULT_CONFIG`; it is the safe value.
Boolean keys accept only a JSON boolean or one of `true/false`, `1/0`,
`yes/no`, `on/off` (case-insensitive, trimmed). Any other value is rejected with
`invalid_boolean:<key>` and the exchange service is disabled; the bot reports
`not configured`. Never rely on a string like `"false"` being interpreted
loosely.

| Key | Default | Meaning | Safe value |
|---|---|---|---|
| `exchange_enabled` | `[]` | Venues allowed to receive submissions. A comma-separated string is split. Each name must exist in the registry, otherwise `unknown_exchange_in_config:<name>`. | Add one venue only while testing; empty blocks all. |
| `exchange_access_profile` | `general` | Venue scope filter: `general` or `iran`. | `general` unless you operate under the `iran` profile. |
| `exchange_sandbox` | `true` | Route submissions to the venue sandbox. | `true` until live activation. |
| `exchange_shadow_mode` | `true` | Record shadow rows without placing orders. | `true` until the soak passes. |
| `exchange_live_enabled` | `false` | One of the live-activation gates. | `false`. |
| `exchange_live_review_id` | `""` | ADR id whose `Status:` must read `accepted`. | `""` until the ADR is accepted. |
| `exchange_attested_keys` | `[]` | Venues whose key has been attested. | Empty until the operator attests. |
| `exchange_symbol_allowlist` | `[]` | Symbols allowed to submit. **An empty list refuses every order.** | List each traded symbol explicitly. |
| `exchange_max_order_notional_usdt` | `50.0` | Per-order notional cap in USDT. | Low; raise deliberately. |
| `exchange_max_daily_notional_usdt` | `200.0` | Daily notional cap per venue in USDT. | Low; raise deliberately. |
| `exchange_max_price_deviation_pct` | `2.0` | Maximum order price deviation from the reference. | `2.0` or tighter. |
| `exchange_max_spread_pct` | `0.5` | Maximum top-of-book spread to trade. | `0.5` or tighter. |
| `exchange_ledger_path` | `runs/live_ledger.db` | SQLite ledger file. | Keep under `runs/`. |
| `exchange_reconcile_interval_seconds` | `60` | Reconciliation loop period. | `60`. |
| `exchange_unknown_after_seconds` | `120` | Age after which a stuck `pending_submit`/`submitted` row escalates to `unknown`. | `120`. |
| `exchange_request_timeout_ms` | `15000` | ccxt client request timeout in milliseconds. | `15000`. |
| `exchange_permission_cache_seconds` | `600` | Live key-permission check cache lifetime. | `600`. |
| `execution_dry_run` | `true` | Paper instead of live for the exchange path. One of the live-activation gates. | `true`. |

## 13. Troubleshooting

| Symptom | Action |
|---|---|
| No signals | Check `last_errors` via `/health`; `mtf_data_missing` on thin data is expected |
| Redis missing | Caching disables automatically; no action needed |
| ML missing | Signal pipeline continues without ML scores; check `model_unavailable` log lines |
| `Failed to create encryptor` | Mounted secret and `.env` disagree; rotate per section 2 |
| Stale paper positions | Caller supplied no mark price; equity excludes them until fresh marks arrive |
| Scheduler silent after restart | Check `runs/scheduler.db` readability; verify `/health` |
| Golden mismatch after re-record | Expected only when fixture data changed; otherwise investigate before committing |
| Podman TLS timeouts on pull/build | MTU blackhole in the podman-machine network: `podman machine ssh -- "sudo -n ip link set eth0 mtu 1280"` (runtime-only, repeat after machine restart) |
| CoinGecko `error_code":10011` ("use api.coingecko.com for Demo key") | Set `coingecko_api_tier` to `demo` (public host, `x_cg_demo_api_key` param) or `pro` (pro host, `x-cg-pro-api-key` header) in `config.json`; default is `demo` |
| Cloudflare 403 from CryptoPanic | The network is blocked by Cloudflare. `UpstreamUnavailableError` now counts toward the circuit breaker, so repeated calls stop instead of retrying every cycle. Confirm provider access from this network (U6) |
| `Connection timeout` to `fapi.binance.com` | Network or regional reachability to Binance futures. Spot on `api.binance.com` is unaffected. Test with `Invoke-WebRequest https://fapi.binance.com/fapi/v1/ping -TimeoutSec 10` (U3) |
| `getaddrinfo failed` for Redis | The configured `REDIS_HOST` does not resolve. Check the host in `.env` against the Redis Cloud dashboard (U2). Caching stays disabled until it resolves |
| `[SSL: WRONG_VERSION_NUMBER]` for Redis | `REDIS_SSL` is true but the endpoint terminates plain RESP. Set `REDIS_SSL=false` for ports that are not TLS (Redis Cloud exposes both; the `rediss://` port is usually the one ending in a different last digit) |
| `Redis GET failed: Too many connections` / `No connection available` | The pool is exhausted or the server rejected the client count. Tune `REDIS_MAX_CONNECTIONS` and `REDIS_POOL_TIMEOUT`; cache operations degrade to a miss and never fail a fetch, so this is a warning, not an outage |
| `database is locked` | Should not recur: `IndicatorHistoryWarehouse` now uses WAL, a 30 s busy timeout, and a per-instance `asyncio.Lock`. If it returns, check for another process holding `runs/indicator_history.db` |
| `getaddrinfo failed` for `api.coindesk.com` | The host does not resolve (verified 2026-10-23). CoinDesk news is off by default via `coindesk_news_enabled`; leave it off unless the host resolves |
| `Protocol not found` from `api.llama.fi` | The chain TVL endpoint is `/v2/chains`, not `/tvl/chains` |
| Messari 404 on every asset | `data.messari.io` returned 404 for the API root as well as every asset slug on 2026-10-23. Treat as an unavailable provider, not a slug bug |

## 14. Paper execution path (2026-10-29)

`/paper` now executes end to end in paper mode. It first calls
`TradingService.run_paper_candidates([timeframe])`, which runs the quick
analysis and applies the same candidate selection as full analysis
(ranking, portfolio ranking, meta-label ranking, event veto, per-timeframe
and global caps), then executes every selected candidate. The path never
reaches the exchange layer.

- **Kill switch**: `paper_execution_enabled` (default `true`). Set it to
  `false` in `config.json` and restart to disable `/paper` and the paper
  resolution loop. `execute_signal` then returns
  `{"ok": false, "reason": "paper_execution_disabled"}`.
- **Persistence**: `paper_positions_opened` and `paper_positions_closed` in
  `runs/paper_ledger.db` are append-only. The open book is the opened rows
  minus the closed rows; `TradingService.initialize()` rehydrates it and
  reconstructs cash and realized PnL from the ledger. New closing rows store
  the exit fee in `fee` and funding in `funding`; `pnl` stays the net value
  returned by the close, and old rows keep their recorded values. A ledger
  read error blocks new entries with `portfolio_state_unavailable` instead of
  falling back to `initial_cash`.
- **Resolution**: `main.py:_paper_resolution_loop` runs every
  `outcome_watch_interval_minutes` and closes the open positions through the
  domain resolver on `fetch_ohlcv_range`. A `no_data` window keeps a
  position open.
- **Rejection reasons** in the log / command reply: `unsupported_mode`,
  `paper_execution_disabled`, `portfolio_state_unavailable`,
  `duplicate_signal`, `no_mark_price`, `risk_rejected`, `unfilled`.
- **Backup before upgrade**: the first run of the new code adds the
  `entry_quote_volume` column to `signal_resolutions`. Copy
  `runs/paper_ledger.db` to `runs/backup/paper_ledger-<UTC timestamp>.db`
  first. The migration is idempotent and touches no trigger or CHECK.

### Cost model v2

`paper_cost_model` in `ConfigManager.DEFAULT_CONFIG` is a placeholder. The
fee (`maker_fee_rate` / `taker_fee_rate`) and the funding
(`funding_rate_per_period`) defaults are venue-neutral and must be replaced
with the operator's venue values in `config.json` before the report numbers
are trusted. `docs/performance-worked-example-v2.md` shows the arithmetic.

## 15. Feature store and continuous learning

### Feature store

- `feature_store_enabled` (default `false`), `feature_store_path`
  (`runs/feature_store.db`), `feature_store_min_rows` (`500`).
- Both tables are append-only. A vector is keyed by
  `(symbol, timeframe, candle_time, feature_set_hash)`, so the same candle is
  never written twice and a changed feature list starts a new series.
- When the store is enabled, `TradingService.reconcile_pending_signals` labels
  pending vectors for each pending symbol and timeframe from closed candles.
  A failure is logged and the cycle continues; a repeated call writes no new
  label.
- Training from the store is opt-in: `model_learning.training_source =
  "feature_store"`. The learner falls back to the OHLCV frame and logs why
  when the store is unavailable, the row count is below the minimum, or the
  artifact has no feature list.

### Enabling continuous learning locally (behind the gate)

1. Train the artifacts on the operator machine:
   `python scripts/train_models.py` (network required).
2. Run the review: `python scripts/review_learning_artifacts.py`. It writes
   `runs/learning-review-latest.md` (gitignored runtime output; the tracked
   `docs/remediation/learning-review-2026-10-29.md` is a historical
   artifact) and exits `0` only when every current artifact verifies and
   at least one exists.
3. **Only on exit `0`**, set `model_learning.enabled` to `true` in the
   untracked `config.json`, keeping every other `model_learning` key. Never
   write a secret.
4. On exit `1`, leave `config.json` unchanged. The blocker is recorded in
   `docs/operator_pending.md` (item 10).

The committed default stays `false`. Learning outcomes (`promoted`,
`rejected`, `failed`, `promotion_failed`) and `drift_detected` notices go to
the administrator through the Telegram notifier attached once in
`MainApp.run`. The drift notice is rate limited by
`model_learning.alert_drift_cooldown_hours` (default `24`).

## 16. Outcome notification delay

The outcome notification is still raised on a closed candle, so the delay is
the candle duration plus `outcome_watch_interval_minutes`. The intrabar seam
is reserved (`application/outcome_ports.py:IntrabarPriceFeed`,
`data/intrabar_feed.py:NullIntrabarPriceFeed`) and nothing is wired; see
`docs/adr/ADR-0010-signal-outcome-notifications.md`.

## 17. Golden baselines (updated)

`tests/golden/backtest_cost_v2_baseline.json` is the cost-model-v2 baseline,
written once by `record_cost_v2_baseline()` and never re-recorded for
convenience. The two legacy files are unchanged. The slow suite proves all
three:

```bash
python -m pytest -m slow -q
```

## 18. Profile (Telegram-managed keys and settings)

### What the menu can reach

`/start` shows a third row, `⚙️ Profile`. It covers exchange API keys,
data-provider keys, and the personalizable trading settings: provider
settings, risk and sizing, stop and target, analysis and signal gates, the
paper cost model, notifications and schedule, and reporting. Every row shows
the current value and whether it is the default, and each row has a
`Reset to default` button.

The menu cannot reach the operator-only keys: the exchange access controls
(`exchange_enabled`, `exchange_access_profile`, `exchange_sandbox`,
`exchange_shadow_mode`, `execution_dry_run`, `exchange_live_enabled`,
`exchange_live_review_id`, `exchange_symbol_allowlist`), the safety caps, the
halt controls, `exchange_attested_keys`, infrastructure keys
(`TELEGRAM_BOT_TOKEN`, `ADMIN_CHAT_ID`, the Redis and Sentry values, every
`*_path` and `*_db_path`, `METRICS_PORT`, `metrics_enabled`, cache TTLs, rate
limits, exchange timeouts and reconciliation intervals), data integrity keys
(`min_data_points`, `model_data_limits`, `model_prediction_limit`), the
modeling keys (`model_learning.*`, `drift_*`, `promotion_*`, `feature_store_*`,
`prediction_trace_*`, `ohlcv_store_*`, `model_auto_train_on_predict`), and the
legacy `paper_fee_rate` / `paper_slippage_rate`. Section 3 of
`docs/adr/ADR-0012-exchange-access-profiles.md` keeps every access decision
out of Telegram reach; see `docs/adr/ADR-0013-user-profile.md`.

### Adding an exchange key

1. Open `⚙️ Profile` and choose `Exchange keys`.
2. Pick the venue (eight per page), then `Sandbox` or `Live`, then the field
   (`api_key`, `api_secret`, and `api_passphrase` only where the venue needs
   one), then `Send the key now`.
3. Send the key as a normal message. The bot stores it encrypted, deletes your
   message, and answers with the status only (`set` or `missing`), never the
   value.
4. Saving any field of a venue removes that venue from
   `exchange_attested_keys`, so the permissions check runs again before the
   next submission.

If the message cannot be deleted (a reply older than 48 hours, or a group
chat where the bot lacks the right), the bot answers
`Delete the message manually` and keeps the key stored. Delete the message by
hand.

`Delete this key` has a confirmation step and removes only that one field.

### Adding a service key

`Service keys` lists the five optional data-provider keys
(`CRYPTOPANIC_KEY`, `ALPHA_VANTAGE_KEY`, `COINGECKO_KEY`, `COINDESK_API_KEY`,
`MESSARI_API_KEY`). All five are optional: the features that use them degrade
when the key is missing, and none of them is required for the bot to start.
The same flow applies: send the key, the bot deletes the message and answers
with the status only. Saving one rebuilds the affected fetchers immediately,
so a newly added key is used by the next fetch without a restart.

### Changing a setting

Choice rows (for example `min_trend_strength`, `coingecko_api_tier`,
`outcome_notifications_mode`) and boolean rows are one tap. Number, list and
map rows ask: `Send the new value (range a to b) within 120 seconds`. The bot
keeps one pending action, offers `Cancel`, and validates the value before it
writes it. An out-of-range or wrongly typed value is refused and the previous
value stays.

Where the code already reads a value at call time, the change is applied
immediately and the reply says `applied`. Risk limits update the running
`RiskManager.config` in place, because the paper engine holds a reference to
the same object. Saving a risk limit changes only the limits; the current
equity peak, daily and weekly PnL, and loss streak stay in place. Cost-model
values rebuild the paper engine's cost profile.
The values cached at startup — provider settings, the notification policy, the
scheduler interval, `require_higher_tf_confirmation`,
`initial_cash` — are written and take effect after a restart; the reply says
`applies after restart`.

`TradingService.size_signal` refreshes the risk state before every sizing.
Closes come from `paper_positions_closed` joined with the opened fee
(`net_pnl = pnl - entry_fee`). The daily boundary is 00:00 UTC and the weekly
boundary is Monday 00:00 UTC; each loss percentage divides the closes from its
boundary by `initial_cash + sum(net_pnl of closes before that boundary)`.
`consecutive_losses` counts trailing closes with `net_pnl < 0` ordered by
`(exit_at, position_id)`, and any close with `net_pnl >= 0` resets it. The
equity peak is the maximum of `initial_cash`, realized equity after each
close, stored `equity_snapshots` and current marked equity. A missing ledger,
a read error or a non-positive start equity refuses sizing with
`risk_state_unavailable`. `size_signal` also refuses with
`portfolio_state_unavailable` while `_paper_positions_error` is set after a
failed rehydration, and works again after a later successful rehydration.
`resolve_open_paper_positions` records an equity snapshot after each appended
close, and `execute_signal` records one after each persisted fill, so the peak
survives a restart.

A stored snapshot values each open position like `PortfolioManager.equity`:
`quantity * price` for a long and `quantity * (2 * entry_price - price)` for a
short, with cash already reduced by the position cost. A position without a
mark price contributes `quantity * entry_price`, is marked stale and logged.
Rows written before this fix used a directional-PnL-only formula and are too
low; they are not rewritten and cannot raise the peak wrongly, but they are
unreliable as equity records.

`initial_cash` never resets the paper ledger. The open positions stay open
across the restart. Startup reconstructs cash as `initial_cash + sum(closed
net PnL) - sum(open quantity * entry price + fee)` and realized PnL from the
ledger, so changing `initial_cash` shifts reconstructed cash and equity
history by the difference while realized PnL stays the same.

### Key rotation through Telegram, then a restart

1. Open `Exchange keys`, pick the venue, the environment, and the field.
2. Send the new key. The bot stores it and the venue leaves
   `exchange_attested_keys`, so the next submission re-checks the permissions
   of the new key.
3. Rotate the matching key at the venue itself.
4. Restart the bot (`docs/runbook.md` section 12.4 covers the full rotation
   procedure). Nothing else is required: lookups resolve the profile store
   first, and no gateway is cached between submissions.

### Storage and guard rails

Non-secret values go to `config.json` through `ConfigManager.set`, and the new
keys are listed in `ConfigManager.DEFAULT_CONFIG`, which stays the single
source of defaults. Secrets go to `runs/profile_keys.enc.json`, one Fernet
token per value, written to a temp file and moved with `os.replace`, with
`600` permissions where the operating system supports it. `runs/` is already
gitignored. Secrets never enter `config.json`, the logs, the error text, or
the chat history.

When `SECRET_ENCRYPTION_PASSWORD` is missing, the menu refuses to store a key
and says so. Nothing is written. The existing `.env` encrypted path
(`ENCRYPTED_<NAME>`) still works as the fallback, and the plaintext rule of
`credentials_usable` is unchanged: a plaintext key in `.env` keeps credentials
disabled for that venue.

## 19. Portfolio correlation risk (operator-controlled, ships `off`)

### 19.1 What it does

The release adds book-level checks on top of the per-trade checks that
`RiskManager.evaluate` already runs. Every symbol in the universe gets a daily
log-return series on inner-joined timestamps, the covariance is the
Ledoit-Wolf shrinkage estimate, and the checks are:

| Check | Limit key | Effect |
|---|---|---|
| Cluster exposure | `max_cluster_exposure_pct` (25) | exposure inside one correlation cluster |
| Book volatility | `max_daily_portfolio_vol_pct` (2.5) | daily book volatility as a fraction of equity |
| Historical CVaR95 | `max_portfolio_cvar95_pct` (4.0) | worst 5% daily returns as a fraction of equity |
| Effective bets | `min_effective_bets` (2.0) | `1 / sum(p_i^2)` over risk contributions |
| Minimum scale | `min_portfolio_scale` (0.25) | a scaled-down entry below this is refused |

The ranking step gains a diversification preference: candidates are re-ordered
by score times a correlation penalty (same direction only) times a risk-budget
bonus measured against the HRP reference. The per-timeframe cap and
`max_signals_per_run` are unchanged.

Nothing is ever closed automatically, nothing is hedged, and no order is
routed. `enforce` can only shrink or refuse a new entry.

### 19.2 Configuration (operator-only)

These keys live only in `ConfigManager.DEFAULT_CONFIG`, are not part of the
Telegram profile, and are overridden in the untracked `config.json`. An
out-of-range value raises `ValueError` and the stack refuses to start.

| Key | Default | Bounds | Meaning |
|---|---|---|---|
| `portfolio_risk_mode` | `"off"` | `off`/`shadow`/`enforce` | `off` is byte-identical to the previous release |
| `portfolio_corr_lookback_days` | `180` | 60�730 | daily candles requested per symbol |
| `portfolio_corr_min_overlap_days` | `60` | 30�lookback | common bars a symbol needs to stay in the view |
| `portfolio_cluster_corr_threshold` | `0.7` | 0.3�0.95 | correlation that merges two symbols into one cluster |
| `max_cluster_exposure_pct` | `25.0` | 1�100 | cap for one cluster's absolute exposure |
| `max_daily_portfolio_vol_pct` | `2.5` | 0.1�10 | daily book volatility budget |
| `max_portfolio_cvar95_pct` | `4.0` | 0.1�20 | historical CVaR95 cap |
| `min_effective_bets` | `2.0` | 1�10 | minimum effective bets after adding a candidate |
| `correlation_penalty_weight` | `0.5` | 0�1 | weight of the ranking correlation penalty |
| `risk_budget_bonus_weight` | `0.1` | 0�0.5 | weight of the HRP budget factor |
| `min_portfolio_scale` | `0.25` | 0.05�1 | smallest accepted scale factor |

### 19.3 Rollout

1. Set `portfolio_risk_mode` to `shadow` in `config.json`. Behavior does not
   change; the log records what `enforce` would have done.
2. Run at least 14 daily cycles and review the `portfolio_risk_shadow` lines:
   they carry the symbol, the timeframe, the scale `k`, the binding check and
   `would_reject`. In `shadow` mode every selected candidate is sized once
   per cycle (`_select_candidates` calls `size_signal` for the log only), so
   the sizing records are complete without any manual `/exchange_execute`.
3. Set `portfolio_risk_mode` to `enforce` only after the exit criteria below.
4. Roll back at any moment by setting the mode to `off` and restarting. No
   position, no ledger row and no state file depends on the mode.

Exit criteria for moving from `shadow` to `enforce`:

- the risk view was built in at least 98% of cycles (`portfolio_view_unavailable`
  in fewer than 2%);
- the rejection rate is between 5% and 40% of the sized candidates;
- no single check rejected more than 80% of the candidates;
- no non-finite value ever reached a log line or a size.

### 19.4 Reading the log

| Event | Level | Meaning |
|---|---|---|
| `portfolio_view_unavailable` | warning | fewer than two symbols had enough overlap, or the build failed; ranking keeps the base order and enforce refuses the entry |
| `portfolio_risk_shadow` | info | what `enforce` would have done (ranking order, or `k`, binding check and `would_reject`) |
| `portfolio_risk_reject` | warning | enforce refused an entry with `portfolio:<check>` |
| `portfolio_view_symbols_dropped` | warning | the symbols excluded for insufficient overlap |

The refusal reasons are `portfolio:halt`, `portfolio:cluster`, `portfolio:vol`,
`portfolio:cvar`, `portfolio:effective_bets`, `portfolio:min_scale` and
`portfolio:corr_unavailable`.

### 19.5 Known limitations

- The view is built once per analysis cycle (keyed by run id) and once per UTC
  day for `/paper` and `/exchange_execute` (keyed by `exec-<date>`); the cache
  keeps up to four cycle keys and evicts the oldest beyond that, so a cycle
  view and the execution view coexist. A first enforce-mode order right after
  a restart builds it before sizing.
- A symbol outside the built risk view is refused in `enforce` with
  `portfolio:symbol_outside_universe` (warning logged in `shadow` too,
  where the size decision is unchanged; `off` ignores it) even though
  `RiskManager` could size it, because the covariance is estimated on the
  configured universe. `portfolio:corr_unavailable` now means the view
  itself could not be built or priced. See Q-05 in `docs/open_issues.md`.
- The CVaR check assumes CVaR95 is nondecreasing in the scale factor, which
  holds for the 5% tail of a linear combination but is not proven for every
  book.
- Prometheus counters for portfolio decisions and view builds are emitted
  only when `metrics_enabled=true` (section 7); the structured log events
  remain the always-on evidence.

## 20. Determinism test isolation incident (2026-12-11, third pass S1)

The golden determinism test used to reset indicator history by deleting
files. In the second remediation pass the reset was extended to also
delete the file named by the `indicator_history_path` config key, which
deleted the real configured history file on every slow run. The data in
that file before the pass is lost from this workspace; recovery is an
owner action from backup, recorded in `docs/operator_pending.md`.

The test now never deletes or writes any runtime path. It monkeypatches
the warehouse class in `strategy.signal_generator` so every connection
lands on a fresh database under the test's `tmp_path`, and a guard test
asserts the effective path stays under `tmp_path` and that the configured
file's metadata is unchanged across a warehouse write/read. If you ever
see a determinism failure mentioning indicator history, check the
configured path first; never "fix" it by deleting configured runtime
files from a test.

## 21. Meta-label

### 21.1 What it does

A calibrated XGBoost meta-model scores each candidate signal with a
probability that the signal succeeds. Ranking uses it to re-order (and
in `enforce`, drop candidates without a probability); sizing uses it as
the Kelly win-rate. Probabilities come from stored feature vectors
(feature store) plus the three auxiliary features (direction,
timeframe, confidence) computed at inference.

### 21.2 Default and configuration

| Key | Default | Meaning |
|---|---|---|
| `meta_label_mode` | `"off"` | `off`/`shadow`/`enforce` |
| `meta_label_threshold` | `0.55` | enforce ranking cutoff |
| `meta_label_min_samples` | `300` | minimum labeled rows to train |
| `feature_store_enabled` | `false` | record feature vectors at prediction time |
| `feature_store_path` | `runs/feature_store.db` | vector/label store |
| `artifact_refresh_seconds` | `300` | shared artifact cache refresh (section 24) |

Startup refuses (exit 2) when the mode is shadow/enforce but
`feature_store_enabled` is false. In `enforce`, sizing without a
probability returns `meta:unavailable`; shadow and off never change
sizing. Feature contract: `store_feature_set_hash` covers base
features only (the model-side `feature_set_hash` also covers the
auxiliaries); inference filters stored vectors by the store hash and
missing features raise instead of imputing 0.0. Artifacts without a
store hash are unusable — retrain with `scripts/train_meta_label.py`
(operator action). Training groups rows by store hash and trains only
the largest group meeting `meta_label_min_samples`.

### 21.3 Rollout and rollback

Enable the feature store first, accumulate labeled rows, train, then
`shadow` (review probabilities vs outcomes), then `enforce`. Roll back
by setting `meta_label_mode=off`.

### 21.4 Known limitations

An artifact trained before the store-hash contract cannot be loaded.
Groups of rows with different feature sets are never mixed into one
training set.

## 22. Validation statistics (CPCV, DSR, PBO, gate)

### 22.1 What it does

Study statistics are computed by one domain function,
`study_statistics`, from trial-registry rows whose `series_kind` is
`walk_forward_oos` or `cpcv_median_path` (legacy rows are excluded and
counted in `trials_total` only). It reports best Sharpe, its DSR
(deflated Sharpe with the expected-max benchmark over valid trials),
and PBO by CSCV with ascending midranks.

### 22.2 Configuration

| Key | Default | Meaning |
|---|---|---|
| `validation_scheme` | `"walk_forward"` | `walk_forward` or `cpcv` |
| `cpcv_groups` | `6` | CPCV groups |
| `cpcv_test_groups` | `2` | test groups per split |
| `cpcv_embargo_pct` | `0.01` | embargo share after each test block |
| `pbo_splits` | `8` | CSCV blocks for PBO |
| `dsr_min_confidence` | `0.95` | DSR pass confidence |
| `validation_gate_mode` | `"off"` | `off`/`shadow`/`enforce` |
| `validation_gate_max_pbo` | `0.5` | PBO ceiling for the gate |
| `validation_gate_min_dsr` | `0.95` | DSR floor for the gate |
| `trial_registry_path` | `runs/trial_registry.db` | registry database |

CPCV scoring builds each test row's model input from a chronological
prefix only: train rows before the row (last 500) plus test rows up
to and including it, sorted by index, so no future row can enter the
features. Returns are computed block by block: the first row of each
contiguous test block uses the close of the last preceding train row
as its previous close. The default `walk_forward` scheme keeps its
previous history and returns unchanged. Verified with a recording
dummy model (no input index past the current test row, both
integer and datetime indexes) and with a real XGBoost model on
synthetic data (future rows placed before the target row in the
frame change 78 of 101 last-row features, confirming the leak path
through `create_features`; the fixed prefix input contains none).

CPCV full paths (`cpcv_full_paths`) are permutations of all
observations; the CPCV objective is the median path Sharpe, recorded
as `cpcv_median_path`. The median is the lower median (owner
decision, 2026-12-13): for an even path count it is the lower of the
two middle path Sharpes, never their mean, and the recorded series
is the lowest-indexed path attaining it, so
`sharpe(returns) == sharpe == objective` always holds. With the
defaults (`groups=6, test_groups=2`, 5 paths) this is the middle
path, unchanged. `cpcv_report` deflates only when benchmark
inputs are provided. The promotion gate lives on
`evaluate_promotion` as an optional input: shadow logs
`validation_gate_shadow: decision=<pass|fail> reasons=<...>`, enforce
refuses on fail (fail-closed on any `None` statistic). Training
promotion now passes the configured mode and thresholds with
`validation_stats=None` (no producer exists yet): in shadow mode the
gate is evaluated for training promotion, the outcome is unchanged,
and the entry decision gains a `validation_gate` result; it has no
effect on live signals. `scripts/train_models.py` exits 2 before any
setup for an unknown mode or for `enforce`, and startup refuses
`validation_gate_mode=enforce` with exit 2 (same pattern as the
meta-label feature-store check); `off` stays the default. The
threshold defaults are not owner-confirmed and must not drive any
decision until confirmed in writing; shadow activation first needs a
real producer (see ADR-0018 amendment), and enforce needs a reviewed
shadow period plus written owner confirmation.

`scripts/run_trial_study.py` records trials for one study
(`--study`, `--trials` 1–200 default 20, `--registry` default
`runs/trial_registry.db`). The default objective (`--symbol`, `--timeframe`,
`--model-type` lstm/xgboost) reads local stored candles only from the OHLCV
store (`--ohlcv-store-path`, default `ohlcv_store_path` from config; no
network), builds a `HyperparameterOptimizer` over a temporary artifact root
(`--artifact-root` overrides it; fold models never touch production
artifacts or pointers), and scores each trial with the optimizer's
walk-forward validation series aggregated by `purged_objective_score`.
Fewer than 200 stored rows exits 2 and writes nothing. An injectable
`objective_factory` still takes precedence for callers that supply their
own objective. The operator runs it against the real registry — the agent
never does (remediation tests used `tmp_path` only).

### 22.3 Rollout and rollback

Statistics are report-only. Enable the gate in shadow first; enforce
only after the owner confirms both thresholds. Roll back by setting
`validation_gate_mode=off`.

## 23. Execution model v3

### 23.1 What it does

`execution_model_version=v2` (default) charges fees/slippage plus the
legacy side-agnostic continuous funding term. `v3` charges
fees/slippage exactly once, plus square-root market impact, plus one
signed funding term. Sign convention: a positive
`funding_rate_per_period` means longs pay shorts — a long's funding
cost is positive, a short's is negative (income). Funding accrues per
whole funding period (`floor(holding_hours / funding_period_hours)`).

### 23.2 Configuration

| Key | Default | Meaning |
|---|---|---|
| `execution_model_version` | `"v2"` | `v2` or `v3` |
| `paper_cost_model` | see `ConfigManager.DEFAULT_CONFIG` | fees, slippage, funding, participation (venue-neutral placeholders) |
| `execution_dry_run` | `true` | live orders stay behind this flag |

### 23.3 Parity and rollback

With an `ExecutionCostV3` configured, the paper engine's funding at
close equals the simulator v3 funding (same signal, candles and holding
time, within 1e-12, buy and sell); without one, the legacy continuous
formula is unchanged bit-for-bit. The v2 cost function is
bit-identical to its pre-v3-helper formula (200 seeded exact-equality
cases). Roll back by setting `execution_model_version=v2`.

## 24. HMM regime

### 24.1 What it does

`heuristic` (default) uses volatility/Hurst rules. `hmm_shadow` logs
the HMM state without changing decisions; `hmm` provides the state,
confidence, unknown flag and per-state size multipliers.

### 24.2 Configuration and artifact contract

| Key | Default | Meaning |
|---|---|---|
| `regime_mode` | `"heuristic"` | `heuristic`/`hmm_shadow`/`hmm` |
| `regime_states` | `3` | HMM states (`bear`/`neutral`/`bull` naming at 3) |
| `regime_em_iterations` | `100` | Baum-Welch iterations |
| `regime_unknown_percentile` | `1.0` | unknown-state emission percentile |
| `regime_unknown_size_multiplier` | `0.5` | size multiplier when unknown |
| `regime_min_samples_per_state` | `50` | minimum samples per state for multipliers |
| `regime_multiplier_min` | `0.5` | multiplier floor |
| `regime_multiplier_max` | `1.5` | multiplier ceiling |
| `regime_filter_window` | `200` | observations filtered per resolve (minimum 2) |
| `artifact_refresh_seconds` | `300` | shared artifact cache refresh |

Artifacts carry `observation_mean`/`observation_deviation` and are
scaled with those stored statistics, never the current window's. An
artifact without them fails safe (unknown state) with
`regime artifact lacks standardization statistics; retrain` —
retraining with `scripts/train_regime.py` is an operator action.
Multipliers calibrate only from ledger rows recorded at entry time
(`hmm_state_source='entry'`); pre-change rows are excluded.
`resolve` filters the last `regime_filter_window` observations and
takes the final state. Artifact loads (parameters, multipliers, meta
models) go through the shared cache: unchanged fingerprints serve
from memory, missing artifacts retry after
`artifact_refresh_seconds`.

### 24.3 Rollout and rollback

Train artifacts per symbol/timeframe, run `hmm_shadow` and compare
states/multipliers with the heuristic, then `hmm`. Roll back by
setting `regime_mode=heuristic`.

## 25. LLM event layer

### 25.1 What it does

News items are rendered (XML-escaped, control characters stripped,
titles truncated to 500 chars) and sent to the LLM, which returns
structured market events stored in `runs/llm_events.db`. The event
veto (`event_veto_mode`) blocks known-bad assets (hack/exploit/
delisting/regulatory ban at or above the severity floor) in enforce.

### 25.2 Configuration

| Key | Default | Meaning |
|---|---|---|
| `llm_enabled` | `false` | LLM client on/off |
| `llm_model` | `"claude-opus-5-5"` | model id |
| `llm_timeout_seconds` | `60` | request timeout |
| `llm_max_calls_per_hour` | `20` | hourly call budget |
| `llm_daily_token_budget` | `500000` | daily token budget |
| `llm_prompt_version` | `"v1"` | prompt version stamp |
| `event_veto_mode` | `"off"` | `off`/`shadow`/`enforce` |
| `event_veto_severity_min` | `4` | minimum severity that vetoes |
| `event_veto_hours` | `24` | veto lookback window (hours) |
| `event_veto_types` | `"hack,exploit,delisting,regulatory_ban"` | vetoed event types |
| `event_extraction_enabled` | `false` | scheduled extraction loop on/off |
| `event_extraction_interval_minutes` | `60` | extraction interval (minimum 5) |
| `event_extraction_currencies` | `["BTC", "ETH"]` | news currencies to fetch |

### 25.3 Manual and scheduled extraction

Manual: `python scripts/extract_events.py` (exit 2 when the LLM client
is unavailable, 1 when no news returns, 0 on success). Scheduled: with
both `event_extraction_enabled` and `llm_enabled` true, `main` runs
`_event_extraction_loop`, recording `event_extraction` job runs in the
scheduler store and continuing after failures. The LLM budget is
thread-safe (slot reserved under a lock before the request): at most
`llm_max_calls_per_hour` requests are made per hour.

### 25.4 Fail-closed behavior and rollback

In `enforce`, an unreadable event store blocks all candidates
(fail-closed); in `shadow` a failed read returns no vetoes and changes
nothing; `off` never reads the store. Stored `published_at` values are
normalized to UTC and the window compares via `julianday`, so offset
timestamps fall on the correct side. Roll back by setting
`event_veto_mode=off` and `event_extraction_enabled=false`.

### 25.5 Startup warnings

For the veto to operate on scheduled extraction, three flags must be
on: `event_veto_mode` (`shadow` or `enforce`), `llm_enabled`, and
`event_extraction_enabled`. When the mode is `shadow`/`enforce`, a
missing `llm_enabled` logs a startup warning naming `llm_enabled`, and
a missing `event_extraction_enabled` logs a startup warning naming
`event_extraction_enabled`; both may fire. The store may still be
populated by the manual script. See section 21 for the meta-label
startup refusal (exit 2 without the feature store).

## 26. Telegram read-only commands

All commands in this section are administrator-only, read-only, and
rendered in the profile language (`ui_language`) through
`app/bot_i18n.py`; long output is paged with `app/telegram_paging.py`.

- `/models` — registered model artifacts per symbol/timeframe/model
  type: current version or `none`, version count, and verification
  (`valid`/`invalid`/`missing`). No file paths are shown. When nothing
  is registered it replies `No models registered.`
- `/outcomes [n]` — most recent signal resolutions (`n` 1–20, default
  10): time, symbol, timeframe, side, exit kind, and signed move
  percent. Read-only; the history file is not modified.
- `/digest` — the daily digest text on demand (same text as the
  scheduled digest, which stays plain-text). Sends nothing and writes
  no digest state.
- `/validation` — latest trial study summary (study, trial count,
  best stored value; DSR/PBO only when stored — currently never, so
  they are omitted). Computes no new statistics.
- `/events [severity]` — recent extracted events (severity 1–5 filter
  when given) plus the veto map. Replies disabled while
  `llm_enabled` is false.
- Source-health alerts (no command): `source_health_alerts_enabled`
  (default `false`) and `source_health_alert_min_interval_minutes`
  (default `30`) gate a pure transition evaluator
  (`application/source_health_alerts.py`) that emits plain-text
  degradation/recovery alerts with a per-source minimum interval.
  `MarketDataProvider` creates the `SourceHealthMonitor` in production
  and records real fetch outcomes (OHLCV sources, range fetches, and
  enrichment fetches), registering constructed fetcher source names.
  `/health` reports `Sources: X/Y healthy (U untested)` from that monitor
  where sources with zero recorded successes and failures count as
  untested rather than healthy, and `SourceHealthAdapter` passes its
  `healthy`/`degraded`/`untested` map to alerts (untested entries emit
  no degradation/recovery alert on their own).
  The scheduled analysis loop calls
  `TelegramBotHandler.maybe_send_source_health_alerts` on every tick:
  it snapshots the existing source-health monitor, respects quiet
  hours, sends nothing while disabled, and only advances its
  transition/minimum-interval state after a successful send, so a
  failed send is retried on the next tick and never breaks the loop.
- Weekly report (no command): `weekly_report_enabled` (default
  `false`) gates `application/weekly_report.py`, which builds the
  plain-text (C2) weekly text from the existing performance report.
  The scheduled analysis loop calls
  `TelegramBotHandler.maybe_send_weekly_report` on every tick: it
  respects quiet hours, sends at most once per ISO week, persists the
  sent week in `weekly_report_state_path` (default
  `runs/weekly_report_sent.json`, so the once-per-week guarantee
  survives restarts), and marks the week only after a successful
  send, so a failed send is retried on the next tick.
