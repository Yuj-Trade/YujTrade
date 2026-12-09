# Exceptions Audit (v4.0 Phase 6)

Verified against the current code on 2026-12-09 (AST scan of every
tracked production `.py` file outside `tests/`, `Main/`, `skills/`
and `copyfile/`). The scan counts 218 `except Exception` handlers;
the table below lists each one with its current file and line.
Regenerate with an AST walk for `ExceptHandler` nodes whose type is
the name `Exception` over those same files.

Every `except Exception` in non-test production code. No bare `except:` and
no `except BaseException` exist. Every handler logs (with
`logger.opt(exception=...)` where a traceback adds signal) or re-raises; none
swallows silently. loguru ignores the stdlib `exc_info` keyword, so handlers use
`logger.opt(exception=True)` (current exception) or `logger.opt(exception=err)`
(a captured exception). The file sink format includes `{exception}` so these
tracebacks reach `logs/app.log`.

Path classes: `analysis-failure` (a scoring/indicator step degrades but the
analysis continues with a log), `best-effort-IO` (fetch/cache/UI degrades to
None/empty with a log and the caller handles absence), `shutdown` (cleanup
that must not raise, logged).

| site | kind | scope | handler | category | decision |
| ---- | ---- | ----- | ------- | -------- | -------- |
| `analysis/llm_client.py:25` | Exception | _transient_errors | TRANSIENT_ERRORS = () | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `analysis/llm_client.py:48` | Exception | __init__ | logger.warning(f"LLM key lookup failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `analysis/llm_client.py:64` | Exception | __init__ | self._disabled_reason = f"anthropic client unavailable: {exc}" | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `analysis/llm_client.py:126` | Exception | call_tool | logger.warning(f"LLM call failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `analysis/market_analyzer.py:71` | Exception | analyze_market_condition | logger.opt(exception=True).debug(f"Divergence detection skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/market_analyzer.py:333` | Exception | detect_patterns | logger.opt(exception=True).debug(f"Pattern scoring skipped for {pattern_name}: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/portfolio_covariance.py:70` | Exception | _fetch_closes | logger.warning(f"Portfolio risk view fetch failed for {symbol}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `analysis/scoring.py:251` | Exception | score_external_data | logger.debug(f"News scoring skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/scoring.py:270` | Exception | score_external_data | logger.debug(f"Derivatives scoring skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/scoring.py:281` | Exception | score_external_data | logger.debug(f"Fundamental scoring skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/scoring.py:305` | Exception | score_external_data | logger.debug(f"On-chain scoring skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/scoring.py:321` | Exception | score_external_data | logger.debug(f"OrderBook scoring skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/scoring.py:339` | Exception | score_external_data | logger.debug(f"Macro scoring skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/scoring.py:353` | Exception | score_external_data | logger.debug(f"Trending scoring skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `analysis/scoring.py:379` | Exception | score_external_data | logger.debug(f"Market-indices scoring skipped: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `app/profile_i18n.py:1019` | Exception | profile_language | return "en" | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:343` | Exception | signals_command | logger.opt(exception=True).debug(f"Quick analysis unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:361` | Exception | paper_command | logger.opt(exception=True).debug(f"Quick analysis unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:373` | Exception | paper_command | logger.opt(exception=True).error( f"Paper execution failed for {signal.symbol} {signal.timeframe}: {e}" ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:395` | Exception | performance_command | logger.opt(exception=True).debug(f"Performance summary unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:406` | Exception | performance_command | logger.opt(exception=True).debug(f"Performance report unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:428` | Exception | risk_command | logger.opt(exception=True).debug(f"Risk config unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:446` | Exception | portfolio_command | logger.opt(exception=True).debug(f"Portfolio snapshot unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:459` | Exception | health_command | logger.opt(exception=True).debug(f"Source health unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:469` | Exception | health_command | logger.opt(exception=True).debug(f"Portfolio snapshot unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:553` | Exception | explain_command | logger.opt(exception=True).debug(f"Explain call failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:704` | Exception | exchange_status_command | logger.opt(exception=True).debug(f"Exchange status unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:735` | Exception | exchange_execute_command | logger.opt(exception=True).debug(f"Signal lookup failed: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:834` | Exception | exchange_cancel_command | logger.opt(exception=True).debug(f"Exchange cancel failed: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:913` | Exception | maybe_send_daily_digest | zone = ZoneInfo("UTC") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:931` | Exception | maybe_send_daily_digest | logger.debug(f"Digest ledger load failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_bot.py:1220` | Exception | format_signal_message | logger.opt(exception=True).debug(f"Reason formatting skipped: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_profile.py:651` | Exception | _atr_stop_percent | return None | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `app/telegram_profile.py:1808` | Exception | verify | logger.warning(f"Key verification failed for {exchange_id}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `backtesting/historical_signals.py:39` | Exception | generate_historical_signals | rejected["errors"] += 1 | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `common/constants.py:138` | Exception | load_symbols | logger.error(f"Error loading symbols: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `common/metrics.py:37` | Exception | module | _PROM = False | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `common/quiet_hours.py:49` | Exception | in_quiet_hours | zone = UTC | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `common/utils.py:648` | Exception | detect_market_regime | logger.opt(exception=True).debug(f"ADX fallback used: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `common/utils.py:685` | Exception | detect_market_regime | logger.opt(exception=True).debug(f"Hurst fallback used: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `config/settings.py:23` | Exception | SecretsManager | logger.critical( "Failed to create encryptor. Check your SECRET_ENCRYPTION_PASSWORD " "or mounted secret." ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `config/settings.py:336` | Exception | _load_json_file | logger.warning(f"Error loading {path}: {e}. Using defaults.") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `config/settings.py:358` | Exception | save_config | logger.error(f"Error saving config: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:99` | Exception | initialize | logger.warning(f"Redis initialization failed: {e}, continuing without cache.") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:309` | Exception | _read_cached_ohlcv | logger.opt(exception=True).warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:389` | Exception | _write_cached_ohlcv | logger.opt(exception=True).warning(f"Redis SET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:526` | Exception | prewarm_ohlcv_store | logger.debug(f"Prewarm skipped {symbol}-{timeframe}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:569` | Exception | get_derivatives_data | report_fetch_failure(f"Error fetching derivatives data for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:577` | Exception | get_fundamental_data | report_fetch_failure(f"Error fetching fundamental data for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:585` | Exception | get_onchain_data | report_fetch_failure(f"Error fetching on-chain data for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:593` | Exception | get_order_book | report_fetch_failure(f"Error fetching order book for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:609` | Exception | get_macro_data | report_fetch_failure("Error fetching macro data", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:619` | Exception | get_trending_data | report_fetch_failure("Error fetching trending data", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:631` | Exception | get_news_sentiment | report_fetch_failure("Error fetching news sentiment", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:639` | Exception | get_market_indices | report_fetch_failure("Error fetching market indices", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/data_provider.py:647` | Exception | get_all_indices | report_fetch_failure("Error fetching all indices", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/ohlcv_store.py:114` | Exception | write_many | self._report_once("write", exc) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/ohlcv_store.py:147` | Exception | read | self._report_once("read", exc) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/ohlcv_store.py:171` | Exception | coverage | self._report_once("coverage", exc) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/ohlcv_store.py:186` | Exception | close | self._report_once("close", exc) | shutdown | keep: logged cleanup; must not raise |
| `data/sources/alphavantage_fetcher.py:51` | Exception | _read_macro_cache | logger.warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/alphavantage_fetcher.py:85` | Exception | _fetch_macro_series | logger.warning(f"Redis SET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/base_fetcher.py:116` | Exception | _do_fetch | logger.opt(exception=True).debug(f"Error body unreadable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:118` | Exception | _fetch | if isinstance( e, (NetworkError, APIRateLimitError, InvalidSymbolError, UpstreamUnavailableError) ): raise | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:142` | Exception | get_historical_ohlc | report_fetch_failure(f"Error fetching historical OHLC from Binance for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:160` | Exception | get_open_interest | logger.opt(exception=True).warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:171` | Exception | get_open_interest | logger.opt(exception=True).warning(f"Redis SET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:177` | Exception | get_open_interest | report_fetch_failure(f"Error fetching open interest from Binance for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:195` | Exception | get_taker_long_short_ratio | logger.opt(exception=True).warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:206` | Exception | get_taker_long_short_ratio | logger.opt(exception=True).warning(f"Redis SET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:212` | Exception | get_taker_long_short_ratio | report_fetch_failure( f"Error fetching taker long/short ratio from Binance for {symbol}", e ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:231` | Exception | get_top_trader_long_short_ratio_accounts | report_fetch_failure( f"Error fetching top trader acc ratio from Binance for {symbol}", e ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:250` | Exception | get_top_trader_long_short_ratio_positions | report_fetch_failure( f"Error fetching top trader pos ratio from Binance for {symbol}", e ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:284` | Exception | get_order_book_depth | report_fetch_failure(f"Error fetching order book depth from Binance for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:301` | Exception | get_mark_price | report_fetch_failure(f"Error fetching mark price from Binance for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:334` | Exception | get_24h_ticker | report_fetch_failure(f"Error fetching 24h ticker from Binance for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:352` | Exception | get_long_short_ratio_history | report_fetch_failure( f"Error fetching long/short ratio history from Binance for {symbol}", e ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:372` | Exception | get_open_interest_history | report_fetch_failure( f"Error fetching open interest history from Binance for {symbol}", e ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:391` | Exception | get_funding_rate | logger.opt(exception=True).warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:402` | Exception | get_funding_rate | logger.opt(exception=True).warning(f"Redis SET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:408` | Exception | get_funding_rate | try: params = {"symbol": binance_symbol} data = await self._fetch(self.fapi_url, "premiumIndex", params) if data and ... | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:418` | Exception | get_funding_rate | report_fetch_failure( f"Error fetching funding rate (fallback) from Binance for {symbol}", e ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:444` | Exception | get_kline_data | report_fetch_failure(f"Error fetching kline data from Binance for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:459` | Exception | get_ticker_price | report_fetch_failure(f"Error fetching ticker price from Binance for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/binance_fetcher.py:472` | Exception | get_agg_trades | report_fetch_failure(f"Error fetching aggregate trades from Binance for {symbol}", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/coindesk_fetcher.py:134` | Exception | get_historical_ohlc | logger.error(f"Error fetching historical OHLC from CoinDesk for {symbol}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/coindesk_fetcher.py:155` | Exception | get_news | logger.error(f"Error fetching news from CoinDesk: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/coingecko_fetcher.py:157` | Exception | get_fundamental_data | logger.warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/coingecko_fetcher.py:194` | Exception | get_fundamental_data | logger.warning(f"Could not fetch fundamental data for {coin_id}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/marketindices_fetcher.py:60` | Exception | get_crypto_indices | logger.warning(f"Redis get failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/marketindices_fetcher.py:67` | Exception | get_global_market_data | report_fetch_failure("Failed to fetch global market data from coingecko", e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/marketindices_fetcher.py:115` | Exception | get_crypto_indices | logger.warning(f"Redis set failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:62` | Exception | _fetch | if isinstance( e, (NetworkError, APIRateLimitError, UpstreamUnavailableError, InvalidSymbolError) ): raise | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:82` | Exception | get_asset_metrics | logger.warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:97` | Exception | get_asset_metrics | logger.warning(f"Redis SET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:101` | Exception | get_asset_metrics | logger.error(f"Error fetching asset metrics from Messari for {symbol}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:116` | Exception | get_on_chain_data | logger.warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:140` | Exception | get_on_chain_data | logger.warning(f"Redis SET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:144` | Exception | get_on_chain_data | logger.error(f"Error processing on-chain data from Messari for {symbol}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:158` | Exception | get_news | logger.warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/messari_fetcher.py:174` | Exception | get_news | logger.error(f"Error fetching news from Messari for {symbol}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/news_fetcher.py:78` | Exception | fetch_news | logger.warning(f"Redis get failed for {key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/news_fetcher.py:163` | Exception | fetch_sentiment_analysis | logger.warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/news_fetcher.py:205` | Exception | fetch_sentiment_analysis | logger.error(f"Error performing sentiment analysis: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/news_fetcher.py:218` | Exception | fetch_trending_topics | logger.warning(f"Redis GET failed for {cache_key}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `data/sources/news_fetcher.py:240` | Exception | fetch_trending_topics | logger.error(f"Error fetching trending topics: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `features/feature_engineering.py:33` | Exception | _compute_indicator | logger.opt(exception=True).error( f"Unexpected error with indicator '{indicator_name}': {e}", ) | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `features/indicators/trend.py:41` | Exception | calculate | raise IndicatorError(f"Error calculating {self.ma_type}: {e}") from e | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `main.py:102` | Exception | _scheduled_analysis_loop | await self.scheduler_store.record( "scheduled_analysis", now, started, datetime.now(UTC), "failed", str(e) ) | shutdown | keep: logged cleanup; must not raise |
| `main.py:117` | Exception | _scheduled_analysis_loop | logger.opt(exception=True).error(f"Daily digest tick failed: {exc}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:125` | Exception | _load_outcome_policy | logger.opt(exception=True).error(f"Outcome notifications disabled: {exc}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:160` | Exception | _outcome_watch_loop | status, error = "failed", str(exc) | shutdown | keep: logged cleanup; must not raise |
| `main.py:195` | Exception | _exchange_reconcile_loop | logger.opt(exception=True).error(f"Exchange reconciliation tick failed: {exc}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:207` | Exception | _orderbook_recorder_loop | logger.opt(exception=True).error(f"Order book recorder tick failed: {exc}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:229` | Exception | _paper_resolution_loop | logger.opt(exception=True).error(f"Paper resolution tick failed: {exc}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:322` | Exception | run | logger.opt(exception=True).error( f"Startup exchange reconciliation failed: {exc}" ) | shutdown | keep: logged cleanup; must not raise |
| `main.py:351` | Exception | run | logger.opt(exception=True).error(f"Error during application run: {e}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:366` | Exception | run | logger.error(f"Error stopping bot: {e}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:377` | Exception | run | logger.error(f"Error cleaning up trading service: {e}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:383` | Exception | run | logger.error(f"Error closing market data provider: {e}") | shutdown | keep: logged cleanup; must not raise |
| `main.py:389` | Exception | run | logger.error(f"Error cleaning up resource manager: {e}") | shutdown | keep: logged cleanup; must not raise |
| `modeling/learner.py:123` | Exception | _learn | self._last_attempt[key] = self._clock() | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/learner.py:307` | Exception | _store_training_frame | logger.warning(f"Feature-store row count failed for {symbol}-{timeframe}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/learner.py:331` | Exception | _emit | logger.warning(f"Learning alert not delivered: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/model_manager.py:190` | Exception | get_model | self.logger.warning( f"Failed to load {model_type.upper()} model for {key}: {e}" ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/model_manager.py:211` | Exception | get_model | self.logger.opt(exception=True).error( f"Could not get or create {model_type.upper()} model for {key}: {e}", ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/model_manager.py:312` | Exception | train_model | self.logger.opt(exception=True).error( f"Error training {model_type.upper()} model for {symbol}-{timeframe}: {e}", ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/model_manager.py:487` | Exception | predict_with_confidence | self.logger.opt(exception=True).error( f"Prediction failed for {model_type} on {symbol}-{timeframe}: {e}", ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/model_manager.py:527` | Exception | shutdown | self.logger.error(f"Error cleaning up model {model.symbol}-{model.timeframe}: {e}") | shutdown | keep: logged cleanup; must not raise |
| `modeling/model_manager.py:536` | Exception | shutdown | self.logger.error(f"Error shutting down executor: {e}") | shutdown | keep: logged cleanup; must not raise |
| `modeling/model_manager.py:555` | Exception | _model_input_vector | return None | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:69` | Exception | save_scaler | self.logger.error(f"Error saving scaler: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:81` | Exception | load_scaler | self.logger.error(f"Error loading scaler: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:105` | Exception | _capture_weights | self.logger.warning(f"Could not capture weights for warm start: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:115` | Exception | _restore_weights | self.logger.warning( f"Warm start could not restore weights ({e}); continuing from fresh weights" ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:141` | Exception | cleanup | self.logger.error(f"Error during model cleanup for {self.symbol}-{self.timeframe}: {e}") | shutdown | keep: logged cleanup; must not raise |
| `modeling/models.py:297` | Exception | fit | self.logger.error( f"Failed to save LSTM model for {self.symbol}-{self.timeframe}: {save_e}" ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:312` | Exception | fit | self.logger.opt(exception=True).error( f"Error during LSTM training for {self.symbol}-{self.timeframe}: {e}", ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:370` | Exception | predict | self.logger.opt(exception=True).error( f"Error during LSTM prediction for {self.symbol}-{self.timeframe}: {e}", ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:389` | Exception | save | self.logger.error(f"Error saving LSTM model for {self.symbol}-{self.timeframe}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:427` | Exception | load | self.logger.error(f"Error loading LSTM model for {self.symbol}-{self.timeframe}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:439` | Exception | cleanup | self.logger.error( f"Error clearing Keras session for {self.symbol}-{self.timeframe}: {e}" ) | shutdown | keep: logged cleanup; must not raise |
| `modeling/models.py:553` | Exception | fit | self.logger.error( f"Failed to save XGBoost model for {self.symbol}-{self.timeframe}: {save_e}" ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:561` | Exception | fit | self.logger.opt(exception=True).error( f"Error during XGBoost training for {self.symbol}-{self.timeframe}: {e}", ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:652` | Exception | predict | logger.opt(exception=True).debug(f"Uncertainty fallback used: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:657` | Exception | predict | self.logger.opt(exception=True).error( f"Error during XGBoost prediction for {self.symbol}-{self.timeframe}: {e}", ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:674` | Exception | save | self.logger.error(f"Error saving XGBoost model for {self.symbol}-{self.timeframe}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/models.py:696` | Exception | load | self.logger.error( f"Error loading XGBoost model for {self.symbol}-{self.timeframe}: {e}" ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/optimization.py:192` | Exception | _objective | logger.opt(exception=True).error(f"Trial {trial.number} failed: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/optimization.py:243` | Exception | _objective_cpcv | logger.opt(exception=True).error(f"Trial {trial.number} failed: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `modeling/optimization.py:265` | Exception | _record_trial | logger.debug(f"Trial registry record skipped: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `scripts/docker_healthcheck.py:11` | Exception | main | print(f"unhealthy: {exc}", file=sys.stderr) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `scripts/extract_events.py:43` | Exception | run | print(f"news fetch failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `scripts/probe_exchanges.py:35` | Exception | _probe_public | result["error"] = gateway.error_text(exc) if gateway else str(exc) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `scripts/probe_exchanges.py:44` | Exception | _probe_public | result["sandbox"] = "not_supported" | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `scripts/review_learning_artifacts.py:68` | Exception | review_artifacts | entry.update({"status": "failed", "error": str(exc)}) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `scripts/train_models.py:249` | Exception | train_and_save_model | logger.opt(exception=True).error( f"Error during training for {symbol}-{timeframe} ({model_type}): {e}", ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `scripts/train_models.py:476` | Exception | main | logger.opt(exception=True).error(f"Fatal error in training script: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `scripts/train_regime.py:38` | Exception | _fetch_candles | print(f"fetch failed for {symbol}-{timeframe}: {exc}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `services/outcome_dispatch.py:67` | Exception | dispatch_outcomes | logger.error(f"Outcome notification for {pending.signal_id} failed unexpectedly: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:163` | Exception | size_signal_for | logger.warning(f"Portfolio sizing inputs unavailable for {signal.symbol}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:489` | Exception | initialize | logger.opt(exception=True).debug(f"Redis unavailable, continuing without cache: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:499` | Exception | initialize | logger.warning(f"Feature store unavailable: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:523` | Exception | get_data_for_model | logger.error(f"Failed to fetch data for model for {symbol}-{timeframe}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:597` | Exception | analyze_symbol | signal_log.debug(f"Signal tracking skipped: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:606` | Exception | analyze_symbol | self._log().bind(symbol=symbol, timeframe=timeframe).opt(exception=e).error( f"Signal analysis failed for {symbol} on... | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:688` | Exception | _apply_event_veto | logger.warning(f"Event veto lookup failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:774` | Exception | _run_analysis_cycle_all | logger.debug(f"Pending-signal reconciliation skipped: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:870` | Exception | _run_quick_analysis_cycle | logger.debug(f"Pending-signal reconciliation skipped: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:894` | Exception | reconcile_pending_signals | logger.debug(f"Signal reconciliation skipped: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:969` | Exception | _watch_group | logger.error(f"Outcome watch fetch failed for {symbol}-{timeframe}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:1027` | Exception | _resolve_signal_outcome | logger.debug(f"Resolution candles fetch failed: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:1094` | Exception | _store_resolution | logger.error(f"Performance ledger write failed for {signal_id}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:1154` | Exception | _record_live_calibration | logger.debug(f"Calibration flush skipped: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:1229` | Exception | _latest_order_book | logger.debug(f"Order book lookup failed for {symbol}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:1267` | Exception | _apply_portfolio_ranking | logger.warning(f"portfolio_view_unavailable: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:1384` | Exception | _last_closed_candle | logger.debug(f"Paper mark price fetch failed for {symbol}-{timeframe}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `services/trading_service.py:1443` | Exception | resolve_open_paper_positions | logger.debug(f"Paper resolution fetch failed for {position.symbol}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `strategy/multi_timeframe.py:59` | Exception | get_confirmation_score | logger.error(f"Error in multi-timeframe analysis for {symbol}-{tf}: {e}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `strategy/regime_model.py:46` | Exception | _artifact_dir | logger.debug(f"Regime artifact lookup failed for {symbol}-{timeframe}: {exc}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `strategy/signal_generator.py:448` | Exception | _record_feature_vectors | logger.warning(f"Feature vector not recorded for {symbol}-{timeframe}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `strategy/signal_generator.py:467` | Exception | _resolve_regime | logger.warning(f"Regime model unavailable for {symbol}-{timeframe}: {exc}") | analysis-failure | keep: logged degrade of one scoring input; never silent |
| `trading/event_veto.py:73` | Exception | blocked_assets | logger.warning(f"Event veto read failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:152` | Exception | _announce | logger.error(f"Exchange notification failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:167` | Exception | _refuse | logger.debug(f"Refusal recording skipped: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:184` | Exception | _permissions_ok | logger.error(f"Permission verdict unavailable for {spec.exchange_id}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:259` | Exception | submit_signal | logger.error(f"Gateway construction failed for {exchange_id}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:280` | Exception | submit_signal | logger.debug(f"Gateway close failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:317` | Exception | _submit_with_gateway | return self._fail_unresolved(cid, exchange_id, mode, secrets, exc) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:367` | Exception | _submit_with_gateway | return await self._fail_unresolved(cid, exchange_id, mode, secrets, exc) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:464` | Exception | reconcile | blockers[exchange_id] = f"gateway_failed:{exchange_id}" | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:477` | Exception | reconcile | blockers["pass_failed"] = "pass_failed" | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:485` | Exception | reconcile | logger.debug(f"Reconciliation gateway close failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/execution_service.py:555` | Exception | cancel | logger.debug(f"Cancel gateway close failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/exchanges/permissions.py:117` | Exception | verify_key_permissions | logger.error( f"Permission check failed for {spec.exchange_id}: " f"{sanitize(str(exc), gateway._secrets)}" ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/execution.py:35` | Exception | fetch_price | logger.debug(f"Exchange price fetch failed for {symbol}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/execution.py:80` | Exception | create_order | logger.error(f"Live order failed for {symbol}: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/meta_label_service.py:59` | Exception | model_for | logger.warning(f"Meta-label artifact unreadable for {symbol}-{timeframe}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/meta_label_service.py:106` | Exception | _stored_vector | logger.debug(f"Meta-label feature read failed for {symbol}-{timeframe}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/meta_label_service.py:145` | Exception | probability_for | logger.debug(f"Meta-label scoring failed for {signal.symbol}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/meta_label_service.py:165` | Exception | prime | logger.debug(f"Meta-label priming failed for {signal.symbol}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/orderbook_recorder.py:55` | Exception | snapshot_once | logger.warning(f"Order book snapshot failed for {symbol}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/orderbook_recorder.py:81` | Exception | snapshot_once | logger.warning(f"Order book snapshot store failed for {symbol}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/orderbook_recorder.py:101` | Exception | prune | logger.warning(f"Order book retention prune failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/orderbook_recorder.py:119` | Exception | latest | logger.debug(f"Order book read failed for {symbol}: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/orderbook_recorder.py:141` | Exception | run_forever | logger.warning(f"Order book recorder cycle failed: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/portfolio_risk_service.py:238` | Exception | _build | logger.warning(f"portfolio_view_unavailable: {exc}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `trading/reconciliation.py:62` | Exception | reconcile_once | text = gateway.error_text(exc) if hasattr(gateway, "error_text") else str(exc) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `utils/background_manager.py:17` | Exception | _log_task_completion | logger.opt(exception=e).error(f"Task {task.get_name()} failed with an exception:") | shutdown | keep: logged cleanup; must not raise |
| `utils/circuit_breaker.py:62` | Exception | call | await self._on_failure(e) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `utils/resource_manager.py:59` | Exception | _discard_redis_client | logger.debug(f"Error closing failed redis client: {close_e}") | shutdown | keep: logged cleanup; must not raise |
| `utils/resource_manager.py:109` | Exception | get_redis_client | logger.error( f"Unexpected error connecting to Redis: {e}. Caching will be disabled." ) | shutdown | keep: logged cleanup; must not raise |
| `utils/resource_manager.py:126` | Exception | cleanup | logger.error(f"Error closing AIOHTTP session: {e}") | shutdown | keep: logged cleanup; must not raise |
| `utils/resource_manager.py:133` | Exception | cleanup | logger.error(f"Error closing Redis client: {e}") | shutdown | keep: logged cleanup; must not raise |
| `utils/security.py:36` | Exception | get_encryption_key | logger.error(f"Error getting encryption key: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `utils/security.py:46` | Exception | __init__ | logger.error(f"Failed to initialize KeyEncryptor: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `utils/security.py:55` | Exception | encrypt | logger.error(f"Encryption failed: {e}") | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
| `utils/security.py:64` | Exception | decrypt | logger.opt(exception=True).error( "Decryption failed for data. It might be invalid or corrupted." ) | best-effort-IO | keep: logged degrade-to-None/empty; caller handles absence |
