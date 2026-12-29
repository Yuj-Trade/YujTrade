# Reference

This page mirrors the code layout. Each section names the files that
matter, the public entrypoints, the inputs and failure behavior, and
the tests that pin the contract. It does not repeat values that live
in exactly one place in code; it points at that place.

Layer rule for reading this page: `domain` imports only the standard
library. `application` imports only `domain` and the standard
library. Every other package is infrastructure or orchestration and
may import the layers below it. The rule is enforced by
`tests/unit/test_architecture.py`.

## Entry points

| File | Role | Notes |
|---|---|---|
| `main.py` | Process entrypoint (`MainApp`) | Sets `WindowsSelectorEventLoopPolicy` on win32. Holds `runs/bot_instance.lock`; a second instance exits with code 2. Awaits `create_trading_stack()`, starts metrics/Sentry, the scheduler store when needed, the Telegram handler, background loops (outcome watch, paper resolution, event extraction), and performs shutdown cleanup in order. |
| `services/trading_service.py` | Composition root | `create_trading_stack()` is the only place that builds the stack. Returns `(config_manager, resource_manager, market_data_provider, trading_service)`. The caller owns cleanup: `provider.close()`, `service.cleanup()`, `resources.cleanup()`. |
| `scripts/` | Operator commands | One command per file. See Scripts below. |

Startup contract: missing `TELEGRAM_BOT_TOKEN` or `ADMIN_CHAT_ID`
ends the run with exit code 2 after cleanup. The bot never idles
with Telegram off. See section 6 of the [runbook](runbook.md).

## `domain/`

Pure decision logic. Standard library only, no I/O. If a function
here needs data, the caller passes it in.

| File | Public entrypoints | Contract |
|---|---|---|
| `types.py` | `ReasonCode`, `Candle`, `LevelSet`, `GateConfig`, `SignalDraft`, `Reject` | Shared value types for the pipeline. |
| `outcome.py` | `resolve_outcome`, `resolve_signal_outcome`, `observe_signal_barrier`, `Outcome`, `Resolution`, `OutcomeEvent` | One resolver for live, paper, and backtest exits. Pure: window, coverage, exit reason. |
| `gates.py` | `normalize_confidence`, `passes_quality_gates`, `quality_gate_reason` | Confidence is a 0-100 scale; non-finite input maps to 0. |
| `levels.py` | `validate_levels`, `calculate_levels` | Invalid stop/target geometry is rejected before quality gates. |
| `sizing.py` | `SizingConfig`, `SizingResult`, `calculate_position_size` | Fixed fraction plus volatility cap plus Kelly ceiling, applied by the caller. |
| `costs.py` | `CostProfile`, `cost_per_unit`, `net_r`, `fill_fraction`, `cost_profile_from_config`, `legacy_report_profile`, `legacy_simulator_profile` | One cost model (v2) for report, paper engine, and simulator. Legacy profiles stay frozen so goldens stay byte-identical. |
| `execution_model.py` | `BookFill`, `walk_book`, `square_root_impact`, `funding_payment`, `calibrate_impact_k` | Execution model v3: book walking, impact, single signed funding term. |
| `performance.py` | `net_r_multiple`, `equity_curve`, `max_drawdown`, `sharpe_ratio`, `summarize_closed_trades` (via report consumers) | The one implementation of Sharpe, Sortino, and drawdown formulas. |
| `portfolio_risk.py` | `PortfolioRiskView`, `correlation`, `cluster_labels`, `hrp_weights`, `cvar95`, `effective_bets`, `solve_scale`, `correlation_penalty`, `budget_factor` | Correlation-aware book math. Non-finite input raises `ValueError`. |
| `signal_id.py` | `make_signal_id` | Deterministic unique id per signal; the paper ledger keys on it. |
| `event_schema.py` | `MarketEvent`, `validate_event_payload`, `is_veto_event`, `MIN_SEVERITY`, `MAX_SEVERITY` | LLM event shape and veto classification. |
| `exchange_types.py` | `OrderIntent`, `PlacementResult`, status constants, `TERMINAL_STATUSES` | Frozen exchange value types. No imports outside the standard library. |
| `meta_label.py` | `MetaLabelRow`, `ReliabilityBin`, `Calibrator`, `label_from_reason`, `isotonic_calibrate`, `platt_calibrate`, `apply_calibrator` | Meta-label rows, bins, and calibration. ADR-0020. |
| `regime_hmm.py` | `HMMParameters`, `fit_regime`, `filter_states`, `standardize`, `calibrate_state_multipliers` | HMM regime fit, stored standardization, entry-time calibration. ADR-0019. |
| `cpcv.py` | `cpcv_splits`, `cpcv_path_count`, `cpcv_full_paths` | Combinatorial purged cross-validation splits and full paths. |
| `validation_stats.py` | `sharpe`, `deflated_sharpe`, `expected_max_sharpe`, `pbo_cscv`, `study_statistics`, `validation_gate_decision` | Study statistics (DSR, PBO) and the default-off promotion gate. ADR-0018. |
| `presentation.py` | `format_price`, `format_ratio`, `format_percent`, `format_grouped_whole`, and siblings | Number formats for rendered text. The contract is [Presentation style](presentation-style.md). |
| `telegram_read_models.py` | `ModelStatusRow`, `ResolutionRow`, `EventRow`, `StudyStatus` | Read models behind the read-only Telegram commands. |

Tests: `tests/unit/domain/`, plus `tests/unit/test_architecture.py`
for the import rule. See also ADR-0001 and ADR-0002.

## `application/`

Orchestration over `domain` only. No infrastructure imports beyond
the standard library and `domain`.

| File | Public entrypoints | Contract |
|---|---|---|
| `decide.py` | `decide` | Runs level validation, then gates, then sizing inputs. Rejection returns `None`, never a partial signal. |
| `gate_config.py` | `build_gate_config` | The single gate constructor for both the generator and the service. Thresholds come from `LONG_TERM_CONFIG`. |
| `snapshot.py` | `MarketSnapshot`, `build_snapshot` | Point-in-time market view for scoring. |
| `performance_report.py` | `PerformanceReport`, `PerformanceConfig`, `build_performance_report`, `build_portfolio_summary` | Composes metrics from ledger records. Carries `data_hash` and `config_hash`. ADR-0009. |
| `outcome_policy.py` | `NotificationPolicy`, `build_policy`, `is_eligible`, `failure_state`, `PolicyError` | Outcome notification mode, kinds, timeframes, lower bound, and delivery limits from config. Invalid config disables the feature; it never stops the bot. |
| `outcome_ports.py` | `OutcomeNotifier`, `IntrabarPriceFeed`, `NotificationDeliveryError` | Ports for notification delivery and the (unwired) intrabar feed. |
| `outcome_message.py` | `render_outcome`, `OUTCOME_LABELS` | Renders one outcome event to message text. |
| `exchange_ports.py` | `ExchangeGateway` | Protocol the exchange gateway must satisfy. |
| `exchange_policy.py` | `submission_mode`, `risk_check`, `map_ccxt_status`, `next_status`, `scope_matches_profile`, `GateInput` | Pure exchange policy functions. Scope values: `general`, `iran_only`. |
| `learning_alerts.py` | `LearningEvent`, `AlertBuffer`, `render_learning_event` | Bounded buffer from learner outcomes to the notifier sink. |
| `source_health_alerts.py` | `evaluate_source_health_alerts` | Decides when a source-health alert is due. Default off. |
| `weekly_report.py` | `build_weekly_report_text` | Weekly report text. Default off. |
| `telegram_read_ports.py` | `ModelStatusPort`, `OutcomeHistoryPort`, `EventFeedPort`, `ValidationStatusPort`, `SourceHealthPort` | Read ports for `/models`, `/outcomes`, `/events`, `/validation`, `/health`. |

Tests: `tests/unit/application/`. See ADR-0006 (gates) and ADR-0010
(outcome notifications).

## `data/`

Market data in, validated frames out. All network paths are async.

| File | Public entrypoints | Contract |
|---|---|---|
| `data_provider.py` | `MarketDataProvider` | OHLCV fetch with cache tiers: Redis, then `OhlcvStore` (`runs/ohlcv.db`), then network (binance, coindesk). A tier is served only with at least `limit` rows and a fresh last candle; a network result backfills both lower tiers. Owns `SourceHealthMonitor`. |
| `data_validator.py` | `DataQualityChecker` | Quality gate before analysis. Invalid data raises `InsufficientDataError`; it never becomes a silent no-signal. |
| `ohlcv_store.py` | `OhlcvStore` | One row per `(symbol, timeframe, timestamp)`. Store failures are logged once and never propagate to the caller. |
| `warehouse.py` | `IndicatorHistoryWarehouse` | Indicator-history persistence used by training paths. |
| `source_health.py` | `SourceStatus`, `SourceHealthMonitor` | Per-source counters. A never-probed source reports `untested`, never healthy. |
| `intrabar_feed.py` | `NullIntrabarPriceFeed` | Null implementation of the intrabar port. The outcome watch is not wired to a live intrabar feed. |
| `sources/base_fetcher.py` | `BaseFetcher`, `retry_after_seconds`, `report_fetch_failure` | Shared fetch, retry, circuit-breaker, and rate-limit parking. A 429 or Binance 418 parks the provider for the announced `Retry-After` (default 60 s). |
| `sources/*_fetcher.py` | `BinanceFetcher`, `CoinGeckoFetcher`, `YFinanceFetcher`, `AlphaVantageFetcher`, `CryptoPanicFetcher`, `CoinDeskFetcher`, `DeFiLlamaFetcher`, `MessariFetcher`, `NewsFetcher`, `MarketIndicesFetcher`, `AlternativeMeFetcher` | One fetcher per source, all on `BaseFetcher`. Rate limits: one limiter per provider from `RateLimitRegistry`; `scope` is `endpoint` except `alphavantage`, which is `provider`. |

Config keys that change fetcher behavior: `coingecko_api_tier`
(`demo` or `pro`; any other value raises `ConfigurationError`),
`coindesk_news_enabled`, `messari_enabled`. The runbook previously
described a `messari_asset_slugs` key; no code reads it. Do not set
it expecting an effect. Cache TTLs live in
`ConfigManager.DEFAULT_WEIGHTS_CONFIG["cache_config"]`.

Tests: `tests/unit/data/`. See the rate-limit and OHLCV-cache
sections of [Architecture](architecture.md).

## `features/`

Feature construction for models. Indicator construction is
centralized in `features/indicators/factory.py`
(`IndicatorFactory`); `get_all_indicators` in `all_indicators.py`
lists the full set.

| File | Public entrypoints | Contract |
|---|---|---|
| `feature_engineering.py` | `FeatureEngineer` | Builds the model input frame from candles and indicator history. |
| `feature_store.py` | `FeatureStore`, `canonical_feature_set_hash`, `vector_from_row` | Append-only store (`feature_vectors`, `feature_labels`) of prediction-time vectors, labelled by the next closed candle. Built only when `feature_store_enabled` is true. `TradingService.reconcile_pending_signals` labels pending vectors for each pending symbol and timeframe from closed candles when the flag is true. `training_frame` never returns a label after its cutoff and excludes rows whose feature-set hash differs from the artifact. |
| `indicators/base.py` | `TechnicalIndicator`, `IndicatorInterface`, `last_finite_value`, `finite_column` | Base class and finite-value helpers. |
| `indicators/trend.py`, `momentum.py`, `volatility.py`, `volume.py`, `cycle.py`, `custom.py` | Indicator classes per group (moving averages, MACD, RSI family, Bollinger/ATR family, OBV/VWAP family, cycle and custom price-action indicators) | Each indicator computes one named column group from an OHLCV frame. |

Tests: `tests/unit/features/`.

## `modeling/`

Models, artifacts, promotion, and drift. Prediction never trains
implicitly (`model_auto_train_on_predict=false` in the committed
defaults). A missing, quarantined, or hash-mismatched artifact
yields `model_unavailable`; the pipeline continues with the ML
score component at zero.

| File | Public entrypoints | Contract |
|---|---|---|
| `model_manager.py` | `ModelManager`, `TrainingOutcome`, `compute_oos_metrics`, `ModelDataProvider` | Train/predict orchestration. Data windows come only from `ConfigManager` (`model_data_limits`, `model_prediction_limit`). Holds `LABEL_HORIZON` and `OOS_FRACTION`. |
| `models.py` | `BaseModel`, `LSTMModel`, `XGBoostModel` | TensorFlow LSTM and XGBoost wrappers. At import, TensorFlow logs are set to ERROR; with no GPU device present, `CUDA_VISIBLE_DEVICES` is set internally to `-1`. That variable is written by this module, not an operator setting; do not set it to configure the bot. |
| `artifacts.py` | `ArtifactRegistry`, `build_metadata`, `REQUIRED_METADATA_KEYS` | Models live under `artifacts/<symbol>/<timeframe>/<model_type>/` with a `current.json` pointer. Every version carries verified metadata (`data_start`, `data_end`, `feature_list`, `params`, `git_commit`, `library_versions`, `files_sha256`). A hash mismatch is `model_unavailable`, never a crash. |
| `scaler_io.py` | `scaler_to_dict`, `scaler_from_dict`, `dump_scaler`, `load_scaler` | Scalers persist as validated JSON. Legacy `scaler_*.pkl` files never load. |
| `learner.py` | `ModelLearner`, `LearningSettings`, `LearningOutcome` | Continuous learning, off by default (`model_learning.enabled=false`). One in-flight job per key, bounded concurrency, rejection backoff by doubling interval. Scope and enablement gate: runbook section 15. |
| `promotion.py` | `PromotionPolicy`, `PromotionDecision`, `evaluate_promotion` | Guard that decides whether a candidate replaces the current version. ADR-0008. |
| `drift.py` | `DriftReport`, `ks_statistic`, `build_drift_features` | Kolmogorov-Smirnov drift checks with Bonferroni correction. |
| `meta_model.py` | `MetaLabelModel`, `MetaLabelFit`, `build_model`, `design_row`, `design_matrix` | Meta-label artifact build and scoring. ADR-0020. |
| `optimization.py` | `HyperparameterOptimizer`, `purged_objective_score` | Optuna optimization scored by the purged walk-forward objective. |

Quarantine: a key listed in `runs/quarantine.json` resolves to no
current artifact and never falls back to a legacy `models/` file.
Release is deliberate and verified; see `scripts/release_quarantine.py`
and runbook section 3.2.

Tests: `tests/unit/modeling/`. Decisions: ADR-0007, ADR-0008,
ADR-0018, ADR-0019, ADR-0020.

## `backtesting/`

Deterministic simulation and validation. Every exit resolves
through `domain.outcome.resolve_outcome`, the same function the
live path uses (ADR-0002). Historical paths run with
`include_external=False` and `include_ml=False` unless the holdout
opt-in checks pass (ADR-0005).

| File | Public entrypoints | Contract |
|---|---|---|
| `simulator.py` | `EventDrivenSimulator`, `SimulatorConfig`, `SimulatedTrade`, `RunStats`, `write_trades_csv` | Entry at next open, stop-first, gap-aware exits. Execution model v2 is the default branch; v3 (`EXECUTION_MODEL_V3`) charges funding once with sign. A caller that passes no profile keeps the frozen legacy branch. |
| `walk_forward.py` | `WalkForwardValidator`, `HoldoutGuard`, `Fold`, `CPCVPath`, `cpcv_report` | Chronological splits with purge (`label_horizon`) and embargo (`max(warmup_bars, sequence_length)`). The final 15% is guarded by `HoldoutGuard` and runnable only through `scripts/run_holdout.py --confirm`. |
| `historical_signals.py` | `generate_historical_signals`, `candles_from_frame`, `simulator_inputs_from_signals`, `trade_metrics` | Causal historical signal generation for the simulator. |
| `montecarlo.py` | `simulate_r_multiples`, `expected_r`, `bootstrap_confidence_interval` | Seeded Monte Carlo over R multiples (`DEFAULT_SEED` = 42). |
| `trial_registry.py` | `TrialRegistry` | SQLite trial study registry (v2 schema: `objective`, `series_kind`, legacy migration). Default path `runs/trial_registry.db`. |

Tests: `tests/unit/backtesting/` and `tests/golden/`. Goldens must
stay byte-identical across runs; the slow gate proves it. Procedures:
runbook sections 3.3, 4, 5, and 17.

## `trading/`

Paper execution, risk, exchange execution, and ledgers.

| File | Public entrypoints | Contract |
|---|---|---|
| `paper_trading.py` | `PaperTradingEngine` | Paper fills under the cost model. The path never imports `trading/exchanges/`; `tests/unit/trading/test_paper_execution_guard.py` enforces it. |
| `ledger.py` | `PaperLedger` | Append-only paper ledger. Unique `signal_id`. Tables include `signal_resolutions`, `paper_positions_opened`, `paper_positions_closed`; `load_closed_positions` returns the joined opened fee as `entry_fee`, and `load_equity_snapshots` returns stored equity values for the risk peak. `snapshot_equity` values open positions like `PortfolioManager.equity` (long `quantity * price`, short `quantity * (2 * entry_price - price)`), values a missing mark at entry price and marks the position stale. Rows written before the U03 fix are too low and unreliable; they are never rewritten. One aiosqlite connection per method call (WAL, 30 s busy timeout, schema-once per instance). |
| `live_ledger.py` | `LiveLedger` | Durable exchange order rows (aiosqlite, WAL). Terminal statuses are never rewritten. |
| `risk_manager.py` | `RiskManager`, `RiskConfig`, `build_risk_config` | Per-trade risk: daily/weekly/drawdown halts, exposure limits. `TradingService.size_signal` refreshes the state from ledger closes and equity snapshots before every sizing; missing state returns `risk_state_unavailable`, and a failed rehydration returns `portfolio_state_unavailable`. Unchanged by portfolio risk; portfolio checks run after `evaluate` in the adapter. |
| `margin.py` | `MarginManager`, `MarginState` | Margin state and checks. |
| `portfolio.py` | `PortfolioManager`, `PortfolioSnapshot` | Book state, including `signed_weights(prices, equity)` for the risk view. |
| `portfolio_risk_service.py` | `PortfolioRiskService`, `PortfolioRiskConfig`, `build_portfolio_risk_config` | Adapter that builds the risk view once per cycle and applies checks after `RiskManager.evaluate`. Modes: `off` (default, byte-identical sizes), `shadow` (log `portfolio_risk_shadow`, change nothing), `enforce` (scale by `k` or refuse with `portfolio:<check>`). ADR-0014, ADR-0017; runbook section 19. |
| `orders.py` | `OrderManager`, `BracketOrder` | Order bookkeeping for bracket orders. |
| `execution.py` | `ExecutionEngine`, `ExchangeAdapter`, `FakeAdapter`, `ExecutionResult` | Execution abstraction over adapters. Paper mode is the default route. |
| `meta_label_service.py` | `MetaLabelService` | Loads meta-label artifacts and scores candidates. Modes `off`/`shadow`/`enforce`; enforce without a probability returns `meta:unavailable`. ADR-0020. |
| `event_veto.py` | `EventVetoService` | Vetoes candidates by stored LLM events. Modes `off`/`shadow`/`enforce`; enforce fails closed when the store is unreadable. ADR-0021. |
| `reconciliation.py` | `reconcile_once`, `fetch_snapshot` | Forward-only status repair from venue snapshots. Stops at `unknown` for a human decision; never sends an order, never creates a second row. |
| `orderbook_recorder.py` | `OrderbookRecorder` | Periodic orderbook snapshots for fill estimation. Off by default. |

Exchange subpackage (`trading/exchanges/`). Only this package may
import `ccxt`.

| File | Public entrypoints | Contract |
|---|---|---|
| `execution_service.py` | `ExchangeExecutionService`, `SubmitResult`, `make_client_order_id` | The single decision and submission path. Fail closed at every step: registry, profile scope, credentials, halt flags, submission mode, per-venue reconciliation, market data, risk check, ledger insert, then placement. |
| `factory.py` | `build_gateway` | Builds the gateway for a venue. Ourbit raises until its API inventory is filled. |
| `ccxt_gateway.py` | `CcxtGateway` | Public and authenticated venue calls through ccxt. |
| `authenticated.py` | `AuthenticatedQueries`, `fetch_trading_fee` | Balances, fees, and order lookup by client id. |
| `registry.py` | `ExchangeSpec`, `get_spec`, `all_secret_names`, `iran_only_exchange_ids` | The frozen venue registry (22 specs). Secret names follow `<VENUE>_API_KEY` / `<VENUE>_API_SECRET`. |
| `credentials.py` | `load_exchange_credentials`, `resolve_exchange_secret`, `profile_exchange_secret`, `credentials_usable` | Loads `ENCRYPTED_<NAME>` values only. Plaintext exchange secrets are refused. |
| `gate_inputs.py` | `ExchangeSettings`, `load_exchange_settings`, `build_gate_input`, `parse_bool` | Parses exchange config into gate booleans. |
| `permissions.py` | `verify_key_permissions` | Checks attested key permissions before live use. |
| `confirmation.py` | `issue_confirmation`, `check_confirmation`, `consume_confirmation` | One-time live confirmation codes, 60 s TTL, consumed after the ledger insert. |
| `errors.py` | `ExchangeConfigError`, `OurbitNotReady`, `sanitize`, `log_exchange_error` | Error types and secret redaction for logs. |

Halts: `halted=1` blocks every venue; `halted:<exchange_id>=1`
blocks one venue. Refusals are recorded in `exchange_refusals` with
their reason. Procedures: runbook section 12. Decisions: ADR-0011
and ADR-0012.

Tests: `tests/unit/trading/` and `tests/unit/services/` for the
wiring.

## `strategy/`

Signal construction and lifecycle. Pipeline order in
`TradingService`: `SignalGenerator` to `MultiTimeframeAnalyzer` to
quality gates to `SignalRanking`.

| File | Public entrypoints | Contract |
|---|---|---|
| `signal_generator.py` | `SignalGenerator` | Builds candidate signals. Returns `None` for a healthy no-signal; raises only for analysis failure (bad data, compute errors). Begins and ends a run cycle that memoizes external-data fetches per cycle. |
| `multi_timeframe.py` | `MultiTimeframeAnalyzer` | Requires score at least 0.3 and no direction conflict across timeframes. Pairs and weights live in `common/constants.py`. |
| `signal_ranking.py` | `SignalRanking` (`rank_signals`, `select_diversified`) | Per-timeframe cap first, then `max_signals_per_run`. `select_diversified` re-orders by correlation penalty and HRP risk-budget bonus when portfolio risk is on. |
| `signal_tracker.py` | `SignalTracker`, `OpenSignal`, `PendingNotification`, `AdaptiveThresholdManager`, `MLConfidenceCalibrator`, `make_signal_id` | Owns signal lifecycle, decay, resolution details, and notification claim state (claim, complete, fail with TTL and bounded attempts). |
| `prediction_trace.py` | `PredictionTraceRecorder`, `safe_trace_name` | Optional per-prediction trace rows. Off by default. |
| `regime_model.py` | `RegimeService`, `build_observations` | HMM regime service over stored artifacts. Modes and artifact contract: runbook section 24, ADR-0019. |

Tests: `tests/unit/strategy/`.

## `analysis/`

| File | Public entrypoints | Contract |
|---|---|---|
| `market_analyzer.py` | `MarketConditionAnalyzer`, `VolumeAnalyzer`, `PatternAnalyzer` | Market condition, volume, and pattern analysis feeding scoring. |
| `scoring.py` | `AnalysisScorer` | Combines component scores. Regime weight adjustment runs before scoring (pipeline data flow in [Architecture](architecture.md)). |
| `correlation.py` | `IndicatorCorrelationManager` | Indicator correlation used by scoring weights. |
| `portfolio_covariance.py` | `build_portfolio_risk_view` | Builds a `PortfolioRiskView` from daily log returns on inner-joined timestamps (no zero fill) with Ledoit-Wolf covariance. The only new numpy/scikit-learn consumer for portfolio risk. |
| `llm_client.py` | `LlmClient` | Anthropic client wrapper. Reads `ANTHROPIC_API_KEY` through `SecretsManager`; absent key disables the client with a recorded reason. Thread-safe hourly call cap and daily token budget. |
| `event_extractor.py` | `EventExtractor`, `extract_events`, `extract_events_from_news`, `validate_event_payload` (via schema) | Extracts structured `MarketEvent` rows from news into `runs/llm_events.db`. News fields are XML-escaped in prompts. ADR-0021; runbook section 25. |

Tests: `tests/unit/analysis/`, `tests/unit/strategy/test_correlation.py`.

## `services/`

| File | Public entrypoints | Contract |
|---|---|---|
| `trading_service.py` | `create_trading_stack`, `TradingService`, `size_signal_for`, `build_performance_report_from_ledger`, `build_performance_config`, `build_cost_profile` | Composition root (see Entry points) and the quality pipeline owner. `_select_candidates` is the shared selection path for full analysis and `/paper`: rank, portfolio ranking, meta-label ranking, event veto, caps. `watch_outcomes` drives notify-only outcome detection on closed candles. Sizing goes through the one async `size_signal` path. |
| `outcome_dispatch.py` | `dispatch_outcomes`, `DispatchReport` | Claims, renders, sends, and completes or fails each due notification. Delivery is at-least-once with a claim TTL. |
| `telegram_read_adapters.py` | `ModelStatusAdapter`, `OutcomeHistoryAdapter`, `EventFeedAdapter`, `ValidationStatusAdapter`, `SourceHealthAdapter` | Adapters behind the read-only Telegram commands. |

Tests: `tests/unit/services/`.

## `common/`

| File | Public entrypoints | Contract |
|---|---|---|
| `constants.py` | `TIME_FRAMES`, `SYMBOLS`, `load_symbols`, `LONG_TERM_CONFIG`, `INDICATOR_GROUPS`, `MULTI_TF_CONFIRMATION_MAP`, `MULTI_TF_CONFIRMATION_WEIGHTS`, `SIGNAL_EXPIRY_BY_TIMEFRAME`, `DECAY_HALF_LIFE_BY_TIMEFRAME`, `CANDLE_DURATION_MINUTES`, `candle_duration`, `THRESHOLD_BOUNDS`, `AnalysisComponent` | Frozen thresholds and maps. Timeframes: `1h`, `4h`, `1d`, `1w`, `1M`. Symbols load from `symbols.txt` (deduplicated). Per-timeframe `min_confidence_threshold` runs 82 (1h) to 65 (1M). Do not lower frozen thresholds to pass a test. |
| `core.py` | `Order`, `Position`, `RiskDecision`, `SignalType`, `TrendDirection`, `TrendStrength`, `MarketCondition`, `IndicatorResult`, `FundamentalAnalysis`, `OnChainAnalysis` | Shared dataclasses and enums. |
| `exceptions.py` | `TradingBotException`, `NetworkError`, `DataError`, `ValidationError`, `APIRateLimitError`, `InsufficientDataError`, `ModelError`, `ConfigurationError`, `IndicatorError`, `UpstreamUnavailableError`, `PortfolioRiskUnavailable`, `ArtifactIntegrityError`, and siblings | Exception taxonomy. `InsufficientDataError` is an analysis failure, never a healthy no-signal. `model_unavailable` is an event string, not an exception. Audit: [Exceptions audit](exceptions_audit.md). |
| `cache.py` | `CacheCategory`, `CacheKeyBuilder` | Cache key construction per category. |
| `rate_limit.py` | `RateLimitRegistry`, `configure_rate_limits`, `rate_limit_registry`, `reset_rate_limits` | One limiter per provider, created lazily from config. `snapshot()` reports counters. |
| `metrics.py` | `start_metrics_server`, `init_sentry`, `record_signal`, `record_order`, `record_portfolio_decision`, and sibling recorders | Prometheus counters. Falls back to no-op when `prometheus_client` is absent. Server binds `127.0.0.1` on `METRICS_PORT` (default 9108) only when `metrics_enabled=true`. |
| `artifact_cache.py` | `ArtifactCache`, `artifact_fingerprint` | Shared artifact cache with fingerprint and refresh (`artifact_refresh_seconds`). |
| `quiet_hours.py` | `is_muted`, `in_quiet_hours`, `automatic_signals_allowed`, `outcome_notifications_allowed` | Quiet-hours and mute checks for automatic messages. |
| `utils.py` | `RateLimiter`, `IndicatorNormalizer`, `async_retry`, `calculate_risk_reward_ratio`, `calculate_dynamic_levels`, `detect_market_regime`, `format_number`, and siblings | Shared numeric and async helpers. |

Tests: `tests/unit/common/`.

## `config/`

| File | Public entrypoints | Contract |
|---|---|---|
| `settings.py` | `SecretsManager`, `ConfigManager` | `SecretsManager.get_secret` reads `ENCRYPTED_<KEY>` first (decrypted), then the plain key. Class attributes pin the secret names read at import: `TELEGRAM_BOT_TOKEN`, `ADMIN_CHAT_ID`, `CRYPTOPANIC_KEY`, `ALPHA_VANTAGE_KEY`, `COINGECKO_KEY`, `COINDESK_API_KEY`, `MESSARI_API_KEY`, `SENTRY_DSN`, `REDIS_TOKEN` (into `REDIS_PASSWORD`). `REDIS_URL` overrides the assembled parts (`REDIS_SSL`, `REDIS_USERNAME`, `REDIS_HOST`, `REDIS_PORT`). `ConfigManager.DEFAULT_CONFIG` is the only home of configuration defaults. |
| `logger.py` | `logger`, `FILE_SINK_OPTIONS` | loguru only. Never `print()` or stdlib `logging`. Writes INFO to stdout and DEBUG to `logs/app.log` (10 MB rotation, 7-day retention). `LOG_FORMAT` env var selects `text` or `json` sink formatting. Secret patterns are redacted before write. |
| `profile_schema.py` | Section and kind constants, callback prefix | Keys the Telegram profile menu may reach. Operator-only safety caps are absent here by design, so the profile cannot change them. |
| `profile_keys.py` | `ProfileKeyStore`, `get_store`, `exchange_secret_from_profile`, `provider_key_from_profile` | Encrypted profile key store at `runs/profile_keys.enc.json` (gitignored). Values never reach `config.json`, the logs, or the chat. |
| `profile_presets.py` | `detect_preset` | Profile preset detection for the menu. |
| `profile_validation.py` | `risk_raising_keys`, `cross_field_warnings` | Cross-field validation for profile edits. |

Tests: `tests/unit/config/`, `tests/unit/app/test_profile_*.py`.

## `app/`

Telegram application. All commands are administrator-only.
Presentation rules (channels, escaping, number formats, emoji
allow-list) are the contract in
[Presentation style](presentation-style.md); snapshot and contract
tests enforce them.

| File | Public entrypoints | Contract |
|---|---|---|
| `telegram_bot.py` | `TelegramBotHandler`, `TelegramOutcomeNotifier`, `escape_markdown_v2`, `escape_code_span` | Command handlers: `/paper` (explicit paper execution), `/signals` (report-only), `/models`, `/outcomes [n]`, `/digest`, `/validation`, `/events [severity]` (all read-only), exchange commands, and the profile menu. A whole-message escape and a code-span escape are different functions; mixing them up breaks MarkdownV2. See [Architecture](architecture.md). |
| `telegram_paging.py` | `paginate_lines` | Splits long replies into pages. |
| `telegram_profile.py` | `profile_button`, `ready_venues`, `environments_for`, `looks_like_credential` | Profile menu rendering and credential detection. |
| `profile_service.py` | `ProfileService`, `is_runtime_key` | Applies profile edits and records history. |
| `bot_i18n.py`, `profile_i18n.py` | `t`, `entry_label`, `entry_help` | UI strings and labels (`ui_language` config). |
| `daily_digest.py` | `build_digest_text`, `count_outcomes` | Daily digest text and outcome counts. |

Tests: `tests/unit/app/`. Procedures: runbook sections 18 and 26.

## `utils/`

| File | Public entrypoints | Contract |
|---|---|---|
| `resource_manager.py` | `ResourceManager`, `managed_tf_session`, `managed_resource` | Owns Redis and shared resources. `get_redis_client()` is async; Redis connects in `initialize()` (idempotent), not in `__init__`. `ResilientRedis` never raises into a caller: errors become cache misses or no-ops, reported at most once per five minutes with a suppressed count. |
| `resilient_redis.py` | `ResilientRedis` | Bounded pool (`REDIS_MAX_CONNECTIONS`, default 10; `REDIS_POOL_TIMEOUT`, default 10 s). A saturated pool queues instead of raising. Missing `REDIS_TOKEN` disables caching gracefully. |
| `background_manager.py` | `BackgroundTaskManager` | Supervises named background tasks; failures are logged, not silently dropped. |
| `circuit_breaker.py` | `CircuitBreaker`, `CircuitState`, `CircuitBreakerError` | Per-upstream breaker used by fetchers. |
| `scheduler_store.py` | `SchedulerStore` | SQLite job-run ledger. Default path `runs/scheduler.db`. |
| `security.py` | `KeyEncryptor`, `get_password_from_key_manager`, `build_secrets_encryptor`, `hash_data`, `verify_hashed_data` | Fernet-style encryption from `SECRET_ENCRYPTION_PASSWORD` (mounted secret file first, then environment; legacy `ENCRYPTION_PASSWORD` is not read). With encrypted material present and the salt missing, startup refuses (exit 2). See runbook section 2. |

Tests: `tests/unit/utils/`, `tests/unit/common/test_resource_manager_redis.py`.

## Scripts

| Script | Purpose | Key flags |
|---|---|---|
| `scripts/train_models.py` | Train all models for all configured symbols x timeframes (network), or to a local CSV. Retrains legacy pickle scalers to validated JSON. | `--dry-run` (drift check only), `--warm-start`, `--data PATH`, `--symbol`, `--timeframe`, `--only-on-drift`, `--no-rollback-guard`, `--report PATH`, `--artifact-root PATH` |
| `scripts/release_quarantine.py` | Promote one verified artifact version and release only that key from quarantine. Any verification failure changes nothing. | `--model-type`, `--symbol`, `--timeframe`, `--version` (all required), `--artifact-root` |
| `scripts/encrypt_keys.py` | Encrypt `.env` secrets to `ENCRYPTED_*`. Prompts for the password; never takes it as an argument. | none |
| `scripts/run_holdout.py` | Protected holdout on a local CSV. Never fetches. The state file makes the holdout single-use. | `data` (positional), `--symbol`, `--timeframe`, `--state`, `--out`, `--confirm`, `--force-rerun`, `--with-ml` |
| `scripts/run_walk_forward.py` | Walk-forward validation report on a local CSV. | `data` (positional), `--symbol`, `--timeframe`, `--folds`, `--min-train-fraction`, `--step` |
| `scripts/run_trial_study.py` | Run a named trial study and record it in the trial registry. | `--study` (required), `--trials` (1-200), `--registry`, `--symbol`, `--timeframe`, `--model-type` |
| `scripts/validate_study.py` | Report validation statistics (DSR, PBO) for one study. Read-only. | `--study` (required), `--registry`, `--pbo-splits` |
| `scripts/generate_reports.py` | Environment baseline report. | `--output` (default `runs/environment-baseline.json`) |
| `scripts/generate_performance_report.py` | Paper performance report JSON from the ledger. | `--as-of`, `--output` (default `runs/performance/performance-report.json`), `--ledger` (default `runs/paper_ledger.db`) |
| `scripts/record_backtest.py` | Re-record the legacy backtest golden and the cost-v2 golden. | none |
| `scripts/review_learning_artifacts.py` | Read-only learning artifact review. Exit 0 only when every current artifact verifies and at least one exists. | `[artifact-root] [out]` (positional) |
| `scripts/compare_ledger_and_tracker.py` | Compare ledger rows against tracker state over a window. | `--ledger`, `--tracker`, `--snapshot`, `--since` (ISO-8601) |
| `scripts/exchange_shadow_report.py` | Shadow-soak report from live-ledger shadow rows: deviation stats and refusal counts. | none |
| `scripts/probe_exchanges.py` | Read-only public probe of every registry venue (markets load, BTC/USDT, ticker). Writes no keys, places nothing. | none |
| `scripts/seed_exchange_env_names.py` | Add missing exchange secret names as empty entries in `.env` (plain or `ENCRYPTED_` forms already present are kept). | none |
| `scripts/extract_events.py` | Fetch news once and extract structured market events into the event store. | `--currencies`, `--kind` (default `news`), `--store` (default `runs/llm_events.db`) |
| `scripts/train_meta_label.py` | Train meta-label artifacts from labelled feature-store rows. | `--symbol`, `--timeframe`, `--version` |
| `scripts/train_regime.py` | Train HMM regime artifacts. | `--symbol`, `--timeframe`, `--bars` (default 400), `--version` |
| `scripts/create_fixtures.py` | Regenerate synthetic test fixtures (seeded). `--from-warehouse` builds them from stored warehouse data instead. | `--from-warehouse PATH` |
| `scripts/docker_healthcheck.py` | Container healthcheck used by the Dockerfile `HEALTHCHECK`. | none |
| `tests/golden/record_signals.py` | Re-record the signals golden baseline. | none |

Tests: `tests/unit/scripts/`. Golden hashes must not change unless
the change is a deliberate re-record with real data.

## Tests

Layout: `tests/unit/` (contract tests per package), `tests/golden/`
(deterministic JSON baselines plus their recorders),
`tests/fixtures/`, `tests/mocks/`, `tests/helpers/`,
`tests/support/`. Shared async fixtures live in `tests/conftest.py`.

| Gate | Command | Meaning |
|---|---|---|
| Default | `python -m pytest -m "not slow and not ml" -q` | The commit gate. Counts move; [README](../README.md) states the current numbers. |
| Determinism | `python -m pytest -m slow -q` | Byte-identical goldens across runs. |
| Lint | `ruff check .` and `ruff format --check .` | Must be zero. |
| Types | `mypy domain` | Strict types on the pure core only. |
| Coverage | `python -m pytest -m "not slow and not ml" -q --cov=domain --cov-fail-under=90` | Domain coverage floor. |
| Docs | `python -m pytest tests/unit/scripts/test_doc_style.py -q` | ADR status lines, relative-link resolution, no mojibake markers in `README.md`, `CLAUDE.md`, `docs/**/*.md`. |

Logs are runtime evidence, not a substitute for tests
(`logs/app.log`, loguru, DEBUG level).

## OpenSpec

Spec-driven development lives in `openspec/`. Read
[openspec/AGENTS.md](../openspec/AGENTS.md) before proposing a new
capability, a breaking change, or architecture work. Existing
capability specs live under `openspec/specs/`; active changes under
`openspec/changes/<verb-led-kebab-id>/`. Bug fixes, typos, config
changes, and non-breaking dependency updates do not need a proposal.

## Deployment and CI

| Item | Contract |
|---|---|
| `Dockerfile` | Pinned `python:3.13-slim-bookworm`, non-root `appuser`, `HEALTHCHECK` via `scripts/docker_healthcheck.py`. Asserts `import ccxt` at build time. |
| `docker-compose.yml` | Single `bot` service. Reads the optional gitignored `.env` (`required: false`); no secret values in the compose file. Mounts `./runs`, `./artifacts`, `./logs`. Restart `unless-stopped`. Validate with `docker compose config` or `podman compose config`. |
| `requirements.txt` / `requirements.lock` | Direct pins in `requirements.txt`; the lock is the hash-locked Linux resolution. Regenerate the lock on Linux only. The Dockerfile installs it with `--require-hashes`. |
| `.github/workflows/ci.yml` | Ruff, ruff format check, mypy on `domain`, the default test gate, the domain coverage gate (>=90%), a Docker build, dependency audit, and a secrets guard. |
| `.pre-commit-config.yaml` | Same checks plus a gitleaks secret scan on staged changes. |

Default-off capabilities (`portfolio_risk_mode`, `event_veto_mode`,
`meta_label_mode`, and siblings) stay off until their shadow soak
passes. Activation order and rollback keys:
[Rollout plan](rollout-plan.md).

## Configuration keys

Every key below lives in `ConfigManager.DEFAULT_CONFIG`
(`config/settings.py`, starting at the class body) unless a runtime
override in the untracked `config.json` replaces it. This list names
keys; it does not copy default values. Defaults are written once, in
code, and the safety-critical ones are repeated in
[README](../README.md) and the [runbook](runbook.md) where an
operator needs them at decision time. Indicator weights and cache
TTLs live in `indicator_weights.json` (tracked) and
`DEFAULT_WEIGHTS_CONFIG` respectively.

Run and scheduling: `symbols`, `timeframes`, `signal_threshold`,
`max_signals_per_timeframe`, `enable_scheduled_analysis`,
`schedule_hour`, `app_version`, `timeframe_based_weights`,
`signal_history_ttl_days`, `signal_history_max_entries`,
`performance_ledger_enabled`, `ui_language`, `metrics_enabled`,
`METRICS_PORT`, `scheduler_db_path`.

Model windows and training: `model_data_limits`,
`model_prediction_limit`, `model_auto_train_on_predict`,
`drift_alpha`, `drift_min_window`, `drift_live_window`,
`drift_live_windows`, `promotion_max_directional_accuracy_drop`,
`promotion_max_rmse_increase_ratio`, `prediction_trace_enabled`,
`prediction_trace_dir`, `artifact_refresh_seconds`.

OHLCV store: `ohlcv_store_enabled`, `ohlcv_store_path`,
`ohlcv_store_max_rows_per_series`,
`ohlcv_store_max_staleness_candles`, `ohlcv_prewarm_enabled`.

Model learning (nested under `model_learning`): `enabled`,
`model_types`, `min_interval_minutes`, `min_new_candles`,
`max_concurrency`, `promote`, `drift_gate`, `max_interval_multiplier`,
`live_window`, `training_source`, `alert_drift_cooldown_hours`.

Feature store: `feature_store_enabled`, `feature_store_path`,
`feature_store_min_rows`.

Paper engine and performance: `paper_fee_rate`, `paper_slippage_rate`,
`paper_cost_model`, `performance_rf_annual`,
`performance_periods_per_year`, `performance_min_trades_for_ratios`,
`initial_cash`.

Provider toggles: `coingecko_api_tier`, `coindesk_news_enabled`,
`messari_enabled`.

Risk, stop, and target: `risk_per_trade_pct`,
`max_portfolio_exposure_pct`, `max_single_position_pct`,
`max_concurrent_positions`, `max_daily_loss_pct`,
`max_weekly_loss_pct`, `max_drawdown_pct`, `max_leverage`,
`min_risk_reward`, `volatility_target_pct`, `kelly_fraction`,
`loss_streak_threshold`, `loss_streak_size_multiplier`,
`weekly_loss_reduction_ratio`, `stop_mode`, `stop_percent`,
`target_percent`, `stop_atr_multiplier_base`,
`stop_atr_multiplier_high_adx`, `stop_adx_threshold`,
`target_min_rr_base`, `target_min_rr_high_adx`, `target_adx_threshold`,
`stop_use_structure_levels`, `target_use_structure_levels`.

Gates and analysis window: `full_analyze_timeframes`,
`quick_analyze_timeframe`, `min_confidence_by_timeframe`,
`min_volume_surge`, `min_trend_strength`,
`require_higher_tf_confirmation`, `max_signals_per_run`,
`signal_min_risk_reward_ratio`.

Quiet hours, digest, and outcome notifications: `quiet_hours_enabled`,
`quiet_hours_start`, `quiet_hours_end`, `quiet_hours_timezone`,
`daily_digest_hour`, `notifications_muted_until`,
`outcome_notifications_mode`, `outcome_notifications_since`,
`outcome_notification_kinds`, `outcome_notification_timeframes`,
`outcome_watch_interval_minutes`, `outcome_notification_max_attempts`,
`outcome_claim_ttl_seconds`, `outcome_watch_concurrency`.

LLM and events: `llm_enabled`, `llm_model`, `llm_prompt_version`,
`llm_timeout_seconds`, `llm_max_calls_per_hour`,
`llm_daily_token_budget`, `event_extraction_enabled`,
`event_extraction_interval_minutes`, `event_extraction_currencies`,
`event_veto_mode`, `event_veto_severity_min`, `event_veto_hours`,
`event_veto_types`.

Source health and weekly report: `source_health_alerts_enabled`,
`source_health_alert_min_interval_minutes`, `weekly_report_enabled`,
`weekly_report_state_path`.

Regime (HMM): `regime_mode`, `regime_states`, `regime_em_iterations`,
`regime_unknown_percentile`, `regime_unknown_size_multiplier`,
`regime_min_samples_per_state`, `regime_multiplier_min`,
`regime_multiplier_max`, `regime_filter_window`.

Execution v3 and orderbook: `execution_model_version`,
`orderbook_recorder_enabled`, `orderbook_snapshot_interval_seconds`,
`orderbook_depth_levels`, `orderbook_retention_days`,
`impact_coefficient_k`, `funding_accrual_enabled`.

Validation: `validation_scheme`, `cpcv_groups`, `cpcv_test_groups`,
`cpcv_embargo_pct`, `pbo_splits`, `dsr_min_confidence`,
`validation_gate_mode`, `validation_gate_max_pbo`,
`validation_gate_min_dsr`, `trial_registry_path`.

Meta-label: `meta_label_mode`, `meta_label_threshold`,
`meta_label_min_samples`.

Portfolio risk (operator-only; absent from the Telegram profile
schema, validated on read, out-of-range values refuse startup):
`portfolio_risk_mode`, `portfolio_corr_lookback_days`,
`portfolio_corr_min_overlap_days`, `portfolio_cluster_corr_threshold`,
`max_cluster_exposure_pct`, `max_daily_portfolio_vol_pct`,
`max_portfolio_cvar95_pct`, `min_effective_bets`,
`correlation_penalty_weight`, `risk_budget_bonus_weight`,
`min_portfolio_scale`.

Exchange and execution switches: `execution_dry_run`,
`paper_execution_enabled`, `exchange_enabled`,
`exchange_access_profile`, `exchange_sandbox`, `exchange_shadow_mode`,
`exchange_live_enabled`, `exchange_live_review_id`,
`exchange_attested_keys`, `exchange_symbol_allowlist`,
`exchange_max_order_notional_usdt`, `exchange_max_daily_notional_usdt`,
`exchange_max_price_deviation_pct`, `exchange_max_spread_pct`,
`exchange_ledger_path`, `exchange_reconcile_interval_seconds`,
`exchange_unknown_after_seconds`, `exchange_request_timeout_ms`,
`exchange_permission_cache_seconds`.

Environment variables (read through `SecretsManager`, decouple, or
`os.environ` in the modules named): `TELEGRAM_BOT_TOKEN`,
`ADMIN_CHAT_ID`, `SECRET_ENCRYPTION_PASSWORD`, `REDIS_URL`,
`REDIS_HOST`, `REDIS_PORT`, `REDIS_USERNAME`, `REDIS_SSL`,
`REDIS_MAX_CONNECTIONS`, `REDIS_POOL_TIMEOUT`, `REDIS_TOKEN`,
`CRYPTOPANIC_KEY`, `ALPHA_VANTAGE_KEY`, `COINGECKO_KEY`,
`COINDESK_API_KEY`, `MESSARI_API_KEY`, `ANTHROPIC_API_KEY`,
`SENTRY_DSN`, `TF_CPP_MIN_LOG_LEVEL`, `TF_ENABLE_ONEDNN_OPTS`,
`LOG_FORMAT`, plus one `<VENUE>_API_KEY` / `<VENUE>_API_SECRET` pair
per exchange in the registry (see `trading/exchanges/registry.py`).
`CUDA_VISIBLE_DEVICES` is set internally by `modeling/models.py`
when no GPU is present; it is not an operator setting.
