# Architecture (behavioral contracts moved out of code comments)

Code files carry no rationale comments by rule; this document owns the
contracts that used to live in them.

## Signal error contract (rule 30)

`SignalGenerator.generate_signal` returns `None` for a healthy
"no signal" decision (HOLD between thresholds, risk/reward below minimum,
multi-timeframe conflict, application gate rejection). It raises only for
analysis failure (bad data, data/compute errors), which must reach the
caller and never be converted to `None`. `TradingService` separates the two
via result partitioning: signals flow on, exceptions are counted in
`last_errors` and logged.

## Pipeline data flow (rule 6)

Market Data -> Market Regime -> Existing Weight Adjustment -> Scoring.
Regime detection consumes raw market data; indicator weight adjustment
consumes the regime; scoring consumes adjusted weights. No stage is skipped
or reordered.

## Historical purity (rule 14)

Backtest and holdout paths run with `include_external=False` and
`include_ml=False` so no live-only data leaks into historical evaluation.
`--with-ml` on the holdout is refused unless every current artifact's
`data_end` predates the holdout window.

## Signal ownership (rule 23)

A signal is not analyzable until data passes quality validation; invalid
data raises `InsufficientDataError` (analysis failure), never `None`.

## Composition root (rule 18)

`services/trading_service.py:create_trading_stack()` is the only
composition root: one place builds the config, resources, data
provider and trading service. `main.py` calls it, owns the returned
resources, and cleans them up on shutdown. No parallel wiring graphs.

## Telegram MarkdownV2 contract

Every Telegram message that is sent with `parse_mode=MarkdownV2` must be
valid MarkdownV2, otherwise the Bot API rejects it with "Can't parse
entities" and the command answers nothing. The rules are:

- A message that is escaped as a whole goes through
  `escape_markdown_v2`, which escapes every reserved character **and** the
  backslash. The text must not be escaped a second time in the source: a
  pre-escaped `\(` becomes `\\(` after the second pass, Telegram reads the
  double backslash as a literal backslash and then finds an unescaped `(`.
- A value that is embedded in a code span (between backticks) goes through
  `escape_code_span`, which escapes only the backtick and the backslash.
  Inside a code span the backslash escapes are not processed, so escaping
  the text level would show a stray backslash in front of every dot.
- A message that mixes formatting markers (bold, code spans) with dynamic
  values escapes the values only, never the whole message.

`tests/unit/app/test_markdown_escaping.py` validates every message the bot
can send against a local MarkdownV2 validator, so a reserved character can
never reach the API unescaped.

## Layering

`domain` <- `application` <- everything else. `domain` imports only the
standard library; `application` imports only `domain` and the standard
library. Enforced by `tests/unit/test_architecture.py`.

The portfolio risk work keeps that direction: `domain/portfolio_risk.py` is
stdlib-only math, `analysis/portfolio_covariance.py` is the only new consumer
of numpy and scikit-learn, `trading/portfolio_risk_service.py` is the adapter
that reads config and applies results, and `strategy/signal_ranking.py` gains
`select_diversified` without changing `rank_signals`. No second composition
root exists; `create_trading_stack()` builds the service once.

## Gate ownership

`application/gate_config.py:build_gate_config` is the single source of gate
construction for both the generator and the service. Confidence scaling
lives in `domain/gates.py:normalize_confidence` (0-100 scale; non-finite
maps to 0). Level geometry validation lives in
`domain/levels.py:validate_levels` and runs before quality gates in
`application/decide.py`.

## Paper performance flow

```
reconcile_pending_signals
  -> domain.outcome.resolve_signal_outcome   (pure: window, coverage, exit reason)
  -> trading.ledger.PaperLedger.record_resolution   (append-only signal_resolutions)
  -> strategy.signal_tracker.resolve / update_resolution_details
```

The resolution is a pure domain decision. The service only fetches the
candles, asks the domain and hands the outcome to the ledger; it never
computes an exit price itself and never uses the current market price as
an exit. The ledger row is written before the tracker is synchronised, so
a failed write leaves the signal pending and the next cycle retries it.
`PaperLedger` and `SchedulerStore` open one aiosqlite connection per
method call (WAL + 30 s busy timeout + schema-once per instance); a
shared long-lived connection was tried in third-pass S7 and reverted
because unclosed instances leak non-daemon aiosqlite worker threads that
block process exit (G-23, accepted).

```
PaperLedger.signal_resolutions
  -> services.trading_service.build_performance_report(as_of)
  -> application.performance_report.build_performance_report(records, config, as_of)
       -> domain.performance (net R, equity curve, daily series, MDD, Sharpe, Sortino)
```

The report builder is the only place that composes the metrics, the
service only loads the data and the display layers (the Telegram command
and `scripts/generate_performance_report.py`) only render the result. The
report carries a `data_hash` over the included records and a `config_hash`
over the effective parameters, so the same ledger and configuration always
produce the same report.

Definitions, decisions and limitations: `docs/adr/ADR-0009-performance-metrics.md`.
Worked example: `docs/performance-worked-example.md`.

## Outcome notification flow

```
main.py: OutcomeWatch loop
  -> TradingService.watch_outcomes(policy, now)
       -> SignalTracker.open_signals(now, since)
       -> domain.outcome.observe_signal_barrier   (closed candles only)
       -> SignalTracker.set_outcome_event          (first event wins)
       -> TradingService.reconcile_pending_signals (expiry resolution)
  -> services.outcome_dispatch.dispatch_outcomes(tracker, notifier, policy, now)
       -> SignalTracker.claim_notification / complete_notification / fail_notification
       -> application.outcome_message.render_outcome
       -> OutcomeNotifier.send                     (Telegram in production)
```

The flow is **notify-only**: the observation records an event and never
writes a resolution, never touches the paper ledger and never changes the
outcome of a signal, so the performance report stays reproducible. The
detection uses the closed candles only, therefore the notification delay is
the candle duration plus the watch interval. The delivery is at-least-once
with a claim TTL and a bounded number of attempts.

The policy (`application/outcome_policy.py`) decides the mode, the eligible
kinds, the eligible timeframes, the lower bound and the delivery limits
from the configuration. The channel is the `OutcomeNotifier` protocol
(`application/outcome_ports.py`), so a new channel does not touch the
domain or the loop. There is exactly one stack and one tracker:
`create_trading_stack()` in `main.py` is the only composition root (the
orphaned second-stack module was removed 2026-12-09).

Decisions: `docs/adr/ADR-0010-signal-outcome-notifications.md`.

## Rate limit governance

```
common/rate_limit.py: RateLimitRegistry
  -> one RateLimiter per provider, created lazily from rate_limits config
  -> BaseFetcher._wait_for_slot / _penalize_provider
       -> data/sources/*_fetcher.py  (no module-level limiters)
```

`scope` is `endpoint` by default; `alphavantage` is `provider` because its
free tier budget is five requests per minute in total. A 429 or a Binance 418
parks the provider for the announced `Retry-After` (default 60 s) and the
cooldown blocks every endpoint of that provider, not just the one that was
throttled. `RateLimitRegistry.snapshot()` reports the counters.

## OHLCV cache tiers

```
MarketDataProvider.fetch_ohlcv_data(symbol, timeframe, limit)
  1. Redis      cache:ohlcv:unified:<symbol>:<timeframe>   (hot, TTL per timeframe)
  2. OhlcvStore runs/ohlcv.db                              (durable, one series)
  3. network    binance, coindesk
  -> a network result backfills tier 2 and tier 1
```

The store holds one row per `(symbol, timeframe, timestamp)`, so overlapping
requests merge instead of duplicating. A tier is only served when it holds at
least `limit` rows and its last candle is within
`ohlcv_store_max_staleness_candles` of now; otherwise the request falls
through. Store failures are logged once and never propagate.
`prewarm_ohlcv_store()` fills the configured symbol x timeframe matrix.

## Continuous model learning

```
TradingService.run_analysis_for_all_symbols / run_quick_analysis
  -> learner.request(symbol, timeframe)        (returns immediately)
       -> ModelLearner._learn                  (bounded by max_concurrency)
            -> get_data_for_model              (tier 2 above, usually no network)
            -> ModelManager.train_model(promote=False, warm_start=True)
            -> evaluate_promotion(baseline_oos, candidate_oos)
            -> ArtifactRegistry.promote_version  (only when the guard passes)
```

`predict_with_confidence` never trains: `model_auto_train_on_predict` stays
false. Learning is a separate service gated by `model_learning.enabled`
(default false), one in-flight job per key, a minimum interval that doubles
per rejection, and a minimum number of new candles. A rejected candidate is
versioned but never becomes `current.json`.

Quarantine (`runs/quarantine.json`) sits above this flow: a quarantined key
resolves to no current artifact and no legacy load, training stores new
versions without promoting or caching them, and promotion raises until an
operator releases the key with `scripts/release_quarantine.py` (verified
metadata and hashes, atomic pointer then atomic quarantine update; see
runbook section 3.2). The scheduled analysis loop in `main.py` also ticks
the source-health alerts and weekly report beside the daily digest; both
stay default off, honour profile overrides and quiet hours, advance their
state only after a successful send, and the weekly tick persists its ISO
week under `runs/` so it sends at most once per week across restarts.

Decisions: `openspec/changes/add-continuous-model-learning/design.md`.

## Redis cache client

```
ResourceManager.get_redis_client()
  -> build_redis_url()        REDIS_URL, or REDIS_SSL/REDIS_USERNAME/REDIS_HOST/PORT
  -> BlockingConnectionPool   max_connections=REDIS_MAX_CONNECTIONS, timeout=REDIS_POOL_TIMEOUT
  -> ResilientRedis           get/set/ping/aclose never raise
```

Caching is best effort. `ResilientRedis` turns a `redis.RedisError` into a cache
miss or a no-op and reports once per five minutes with a suppressed count, so an
unreachable or saturated Redis degrades latency, not correctness. The pool
blocks for a free connection instead of raising, which matters for endpoints
that are far away: a saturated pool must queue, not fail a fetch.

## External data fetch scope

```
TradingService.run_analysis_for_all_symbols
  -> SignalGenerator.begin_run_cycle()          memo = {}
  -> analyze_symbol(symbol, timeframe) x N      concurrently
       -> _gather_external_data(symbol)
            memo key = (source, symbol | base_asset | None)
            the memo stores asyncio.Task, so concurrent callers await one fetch
  -> end_run_cycle()                            cancels pending tasks
```

Cycle-wide sources (`macro`, `trending`, `market_indices`) are keyed by `None`
and fetched once per cycle no matter how many symbols or timeframes run.
Per-symbol sources are keyed by symbol; news is keyed by base asset. A failed
source is logged once per cycle, not once per caller.

## Exchange connectivity layers

```
app/telegram_bot.py            admin commands only
        |
services/trading_service.py    create_trading_stack -> _build_exchange_service
        |
trading/exchanges/             everything that may import ccxt
   execution_service.py        the single decision + submission path
   gate_inputs.py              settings and gate booleans
   ccxt_gateway.py             public and authenticated venue calls
   authenticated.py            balances and order lookups by client id
   permissions.py              key permission check
   credentials.py              ENCRYPTED_<NAME> loading only
   confirmation.py             one-time live code
   registry.py                 the 22 frozen ExchangeSpec values
   factory.py                  build_gateway (Ourbit raises)
        |
trading/live_ledger.py         durable order rows (aiosqlite, WAL)
trading/reconciliation.py      forward-only status repair
```

The dependency direction is one way. `domain/exchange_types.py` holds the
statuses and frozen dataclasses with no imports outside the standard library.
`application/exchange_ports.py` holds the gateway Protocol.
`application/exchange_policy.py` holds `submission_mode`, `risk_check`,
`map_ccxt_status`, `next_status` and `scope_matches_profile` as pure
functions. No other package imports `ccxt`:
`tests/unit/test_architecture.py` enforces the domain and application rule and
`tests/unit/trading/test_no_withdraw_calls.py` scans the exchange package.

Order submission is fail closed at every step:

```
submit_signal
  -> registry lookup                KeyError -> unknown_exchange
  -> profile scope                  mismatch -> scope_mismatch
  -> credential load                absent or plaintext -> credentials_missing
  -> halt flag (global or venue)    set -> halted
  -> submission_mode gate           any unmet condition -> refused with a reason
  -> reconciliation per venue       venue not reconciled -> reconciliation_pending:<venue>
  -> live mode                      pre-validation read, then after the insert
  -> market data + normalize        venue error -> refused, no row
  -> risk_check                     rejection -> refused, no row
  -> ledger.append_pending          duplicate -> refused, no second order
  -> live mode                      code consumed after the insert; lost race -> row rejected
  -> shadow                         record only, never place
  -> place_limit_order              network error -> row stays pending_submit
  -> terminal statuses             never rewritten by any path
```

Two halt scopes exist. `halted=1` is global and blocks every venue;
`halted:<exchange_id>=1` blocks only that venue. A submission is refused as
`halted` if either applies. `halt` and `resume` take an optional venue argument;
resuming one venue does not lift a global halt.

Reconciliation runs once at startup and then every
`exchange_reconcile_interval_seconds`. It tracks each venue independently
(`reconciled_venues`); a venue whose gateway fails is recorded in
`reconcile_blockers` keyed by venue and does not block the others. The blocker
map is rebuilt every pass, so it cannot grow without bound. For each
non-terminal row it prefers the stored venue order id and falls back to the
client order id only for a venue whose limit is verified in the ADR. It applies
`next_status` and stops at `unknown` for a human decision; it never sends an
order and never creates a second row. A persistent read failure treats the
snapshot as absent, so a stuck `pending_submit` or `submitted` row escalates to
`unknown` after the threshold with one admin notice; an `open` row is left as
is. While a venue's first pass has not succeeded, its sandbox and live
submissions are refused with `reconciliation_pending:<venue>`.

The live confirmation is issued by the bot: a live request without a code
records nothing and returns a one-time code valid for 60 seconds. The same
command with the code validates it, inserts the ledger row, and only then
consumes the code, so a duplicate signal is refused with `duplicate_signal`
without burning the code and a lost race marks the new row `rejected`. The flip
is a compare-and-set on the control row.

Operator cancellation is explicit and admin-only: `/exchange_cancel <venue>
<client_order_id>` reads the row, refuses a terminal or shadow row, requires a
stored venue order id and credentials, calls `cancel_order` on the venue, then
reads one snapshot and updates the row. Nothing cancels automatically, including
a halt.

Refusals are recorded in `exchange_refusals` with their reason, and shadow rows
carry the reference price taken when the signal was produced. Together these
make the shadow soak measurable: the report computes mean and maximum deviation
and counts each refusal reason.

## Cost model (P3, P5)

```
domain/costs.py
  CostProfile                 frozen: per-leg maker/taker fee, per-leg slippage,
                              funding rate per period, max volume participation
  legacy_report_profile       the previous two-rate report formula, frozen
  legacy_simulator_profile    selects the frozen simulator branch
  cost_per_unit               entry fee+slippage, exit fee+slippage, funding
  net_r                       fill_fraction * (gross_unit - cost_unit) / risk
  fill_fraction               min(1, p * quote_volume / notional)
  first_candle_quote_volume   the first candle at or after created_at
  cost_profile_from_config    {**defaults, **raw}, strict over the documented keys
```

The report, the paper engine and the simulator's v2 branch all charge that
one model. The report derives the fill fraction from a reference notional
(`initial_cash * risk_pct / 100 * entry / risk`) so it does not depend on the
equity path; the simulator uses the actual sized notional; the paper engine
uses `qty * market_price`. `SimulatorConfig.effective_profile()` falls back to
`legacy_simulator_profile(commission_rate, slippage_rate)`, so a caller that
passes no profile keeps the frozen branch and the legacy golden stays
byte-identical. The v2 golden is `tests/golden/backtest_cost_v2_baseline.json`,
written once by `scripts/record_backtest.py:record_cost_v2_baseline`.

## Portfolio correlation risk (4.0.7)

```
services/trading_service.py
  create_trading_stack()
    -> PortfolioRiskService(config_manager, market_data_provider)   (the only builder)

  run_analysis_for_all_symbols
    -> SignalRanking.rank_signals(signals)                     (unchanged order)
    -> if portfolio_risk_mode != off:
         PortfolioRiskService.resolve(run_id)                  (memoized per cycle)
              -> analysis.portfolio_covariance.build_portfolio_risk_view
                   MarketDataProvider.fetch_ohlcv_data(symbol, "1d", limit=lookback+1)
                   inner join timestamps, drop below min overlap, no zero fill
                   returns = ln(close_t / close_t-1)
                   covariance = sklearn LedoitWolf
         PortfolioRiskUnavailable -> portfolio_view_unavailable, base order kept
         SignalRanking.select_diversified(signals, corr, index, book_weights, budget_factors)
         shadow: log portfolio_risk_shadow, keep the base order
         enforce: the diversified order feeds the existing caps

  TradingService.size_signal(signal)                           (async, the one sizing path)
    -> if portfolio_risk_mode != off: ensure_portfolio_risk_view()
    -> sizing_prices(signal): last closed candle of the signal symbol, then
       the mark of every open position on another symbol; any missing mark
       -> (0.0, "no_mark_price")
    -> size_signal_for(signal, portfolio, risk_manager, prices,
                       portfolio_risk=None, meta_label=None,
                       regime_multiplier=1.0, event_veto=None)
       equity/exposure come from prices; volatility comes from
       signal.market_context["volatility"] as current_vol_pct; win rate and
       payoff come from _kelly_inputs
    -> risk_manager.evaluate(...)                              (unchanged)
    -> mode off or portfolio_risk is None: today's result
    -> enforce with no built view: (0.0, "portfolio:corr_unavailable")
    -> PortfolioRiskService.check_entry_with_view(...)          (sync, memoized view)
         halt (book CVaR over cap or book variance over budget) -> portfolio:halt
         solve_scale -> min(cluster, vol, cvar)                 -> binding check
         (cvar scale is re-checked after bisection and only ever
          shrunk by halving until feasible, else 0; ADR-0017)
         metrics (only when metrics_enabled): decisions counter and
         view-build counter in common/metrics.py (S6)
         effective bets below floor                             -> portfolio:effective_bets
         scale below min_portfolio_scale                       -> portfolio:<binding>
    -> shadow: log, return the original decision
    -> enforce: size * k, or (0.0, "portfolio:<check>")
```

Pure math (`domain/portfolio_risk.py`, standard library only): `correlation`,
`cluster_labels` and `leaf_order` (average-linkage agglomeration on
`d = sqrt(0.5 * (1 - rho))`, cut at `sqrt(0.5 * (1 - threshold))`),
`hrp_weights` (quasi-diagonal bisection, inverse variance inside a cluster,
split with `alpha = 1 - V_L / (V_L + V_R)`), `portfolio_series`, `cvar95`,
`effective_bets`, `solve_scale`, `correlation_penalty` and `budget_factor`.
Any non-finite input raises `ValueError`.

The book is converted to signed weights by
`PortfolioManager.signed_weights(prices, equity)` (LONG positive, SHORT
negative, summed per symbol). `trading/risk_manager.py` is unchanged; the
portfolio checks run after `evaluate` in the adapter, never inside it.

Decisions, status and rollout: `docs/adr/ADR-0014-portfolio-correlation-risk.md`.
Operator procedure: `docs/runbook.md` section 19.

## Paper execution path (P4)

```
app/telegram_bot.py:/paper
  -> TradingService.execute_signal(signal, mode="paper")
       1. mode whitelist                 unsupported_mode
       2. paper_execution_enabled        paper_execution_disabled
       3. PaperLedger.has_order          duplicate_signal
       4. TradingService.size_signal     no_mark_price / risk_state_unavailable /
                                         risk_rejected (+ detail)
          (the same async sizing path as /exchange_execute: last closed
          candle valuation, marks for open positions, volatility sizing,
          risk state refreshed from ledger closes and equity snapshots)
       5. PaperTradingEngine.submit_sized(signal, amount)
       6. PaperTradingEngine.fill_order  unfilled
       7. PaperLedger.append_order + append_position_opened + snapshot_equity
  -> main.py:_paper_resolution_loop (paper_execution_enabled, interval = outcome_watch_interval_minutes)
       -> TradingService.resolve_open_paper_positions(now)
            -> fetch_ohlcv_range / domain.outcome / PaperTradingEngine
            -> append_position_closed + snapshot_equity
```

`paper_positions_opened` and `paper_positions_closed` are append-only; the
open book is opened minus closed, and `TradingService.initialize()`
rehydrates it from the ledger. Cash is reconstructed as `initial_cash +
sum(closed pnl - opened fee) - sum(open quantity * entry_price + fee)` and
realized PnL as `sum(closed pnl - opened fee) - sum(open fee)`. A ledger read
error leaves the state unavailable and `execute_signal` and `size_signal`
refuse with `portfolio_state_unavailable`. Equity snapshots value open
positions like `PortfolioManager.equity` (long `quantity * price`, short
`quantity * (2 * entry_price - price)`), and a missing mark is valued at entry
price and logged. New closing rows store the exit fee in `fee`
and funding in `funding`, with `pnl` unchanged. The path never imports
`trading/exchanges/`, `ExchangeAdapter` or `ExecutionEngine`;
`tests/unit/trading/test_paper_execution_guard.py` enforces it. The kill
switch `paper_execution_enabled` (default `true`) disables the whole path.

## Feature store (P7)

```
features/feature_store.py
  feature_vectors  (symbol, timeframe, candle_time, feature_set_hash) UNIQUE
  feature_labels   (feature_vector_id PRIMARY KEY, label_candle_time, label_close)
  both append-only by trigger

ModelManager.predict_with_confidence -> feature_vector + candle_time
  -> strategy/signal_generator.py:get_ml_predictions
       -> FeatureStore.record_vector   (only when feature_store_enabled)
TradingService.reconcile_pending_signals
  -> FeatureStore.pending_pairs
       -> closed candles only (open candle excluded)
       -> FeatureStore.label_pending   (only when feature_store_enabled)
ModelLearner._run_job
  -> FeatureStore.count_labeled / training_frame(label_before=now)
       -> ModelManager.train_model(feature_frame=...)
```

The store is built only in `create_trading_stack()` and only when
`feature_store_enabled`; the default is `false`. Each reconciliation cycle
labels pending vectors for every pending symbol and timeframe from closed
candles; a failed pair is logged and the loop continues, and a repeated call
writes no new label. `training_frame` never
returns a label candle after `label_before`, and a row whose feature-set hash
differs from the artifact's feature list is excluded, so the store cannot
leak. Prediction and training windows still differ (F11); the store removes
the skew only for captured rows.

## Learning alerts (P8)

```
ModelLearner._run_job
  -> LearningEvent(promoted | rejected | failed | promotion_failed | drift_detected)
  -> AlertBuffer.send -> TelegramOutcomeNotifier.send   (attached once by MainApp.run)
scripts/review_learning_artifacts.py  (read-only gate)
  -> exit 0 only when every current artifact verifies and at least one exists
```

Drift is computed on every eligible job whether or not `drift_gate` is on,
and at most one `drift_detected` per key per `alert_drift_cooldown_hours`.
A sink failure is logged and never stops learning. The committed
`model_learning.enabled` stays `false`; local enablement is an operator step
behind the gate.

## Intrabar outcome port (P9)

`application/outcome_ports.py:IntrabarPriceFeed` and
`data/intrabar_feed.py:NullIntrabarPriceFeed` reserve the seam. The outcome
watch is not wired, so the detection stays on closed candles; see the
ADR-0010 amendment.

## Performance metrics (P6)

`domain/performance.py:summarize_closed_trades` is the one implementation of
the Sharpe, Sortino and drawdown formulas. Every consumer uses it: the
report, the paper portfolio summary (`equity_source: "paper_portfolio"`), the
historical trade metrics, the holdout script and the walk-forward script. The
report carries `equity_source: "signal_model"`; the two views are separate by
decision and agree on the same outcomes within `1e-9`. See the ADR-0009
amendment.
