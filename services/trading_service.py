import asyncio
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from analysis.event_extractor import EventExtractor
from analysis.llm_client import LlmClient
from application import performance_report
from application.gate_config import build_gate_config
from application.learning_alerts import AlertBuffer
from application.outcome_policy import NotificationPolicy
from application.performance_report import PerformanceConfig, PerformanceReport
from common import metrics
from common.constants import LONG_TERM_CONFIG, SIGNAL_EXPIRY_BY_TIMEFRAME, candle_duration
from common.core import Position, PositionSide, SignalType, TradingSignal
from common.exceptions import InvalidSymbolError
from common.rate_limit import configure_rate_limits
from config.logger import logger
from config.profile_schema import chained_getter
from config.settings import ConfigManager, SecretsManager
from data.data_provider import MarketDataProvider
from domain.costs import CostProfile, ExecutionCostV3, cost_profile_from_config
from domain.gates import normalize_confidence, quality_gate_reason
from domain.outcome import (
    Resolution,
    event_from_resolution,
    observe_signal_barrier,
    resolve_signal_outcome,
)
from domain.performance import RESOLVER_VERSION, ResolutionRecord, durations_from_timestamps
from domain.types import SignalDraft
from modeling.learner import ModelLearner
from modeling.model_manager import ModelDataProvider, ModelManager
from strategy.multi_timeframe import MultiTimeframeAnalyzer
from strategy.prediction_trace import PredictionTraceRecorder
from strategy.regime_model import RegimeService
from strategy.signal_generator import SignalGenerator
from strategy.signal_ranking import SignalRanking
from strategy.signal_tracker import OpenSignal, SignalTracker, make_signal_id
from trading.event_veto import EventVetoService
from trading.execution import ExchangeAdapter, ExecutionEngine
from trading.ledger import PaperLedger
from trading.meta_label_service import MetaLabelService
from trading.paper_trading import PaperTradingEngine
from trading.portfolio import PortfolioManager
from trading.portfolio_risk_service import (
    PortfolioRiskService,
    build_portfolio_risk_config,
)
from trading.risk_manager import RiskManager, build_risk_config
from utils.resource_manager import ResourceManager

_LEDGER_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class WatchReport:
    detected: int
    groups: int
    failed_groups: int
    settled: int


async def build_performance_report_from_ledger(
    ledger: PaperLedger, config_manager: ConfigManager, as_of: datetime
) -> PerformanceReport:
    records = await ledger.load_resolutions(_LEDGER_EPOCH, as_of)
    return performance_report.build_performance_report(
        records, build_performance_config(config_manager), as_of
    )


def build_performance_config(config_manager: ConfigManager) -> PerformanceConfig:
    defaults = ConfigManager.DEFAULT_CONFIG
    return PerformanceConfig(
        initial_cash=float(config_manager.get("initial_cash", defaults["initial_cash"])),
        risk_per_trade_pct=float(
            config_manager.get("risk_per_trade_pct", defaults["risk_per_trade_pct"])
        ),
        fee_rate=float(config_manager.get("paper_fee_rate", defaults["paper_fee_rate"])),
        slippage_rate=float(
            config_manager.get("paper_slippage_rate", defaults["paper_slippage_rate"])
        ),
        rf_annual=float(
            config_manager.get("performance_rf_annual", defaults["performance_rf_annual"])
        ),
        periods_per_year=float(
            config_manager.get(
                "performance_periods_per_year", defaults["performance_periods_per_year"]
            )
        ),
        min_trades_for_ratios=int(
            config_manager.get(
                "performance_min_trades_for_ratios", defaults["performance_min_trades_for_ratios"]
            )
        ),
        cost_profile=build_cost_profile(config_manager),
        monthly_duration_fallback_minutes=candle_duration("1M").total_seconds() / 60.0,
    )


def build_cost_profile(config_manager: ConfigManager) -> CostProfile:
    defaults = ConfigManager.DEFAULT_CONFIG["paper_cost_model"]
    return cost_profile_from_config(config_manager.get("paper_cost_model"), defaults)


def _utc_moment(value: Any) -> datetime | None:
    if isinstance(value, pd.Timestamp):
        moment = value.to_pydatetime()
    elif isinstance(value, datetime):
        moment = value
    else:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def _regime_multiplier(signal: TradingSignal, regime: Any | None) -> float:
    if regime is None or regime.mode == "heuristic":
        return 1.0
    multiplier = 1.0
    if bool(getattr(signal, "regime_unknown", False)):
        multiplier *= float(getattr(regime, "unknown_size_multiplier", 1.0))
    if regime.mode == "hmm":
        multiplier *= float(regime.multiplier_for(signal.symbol, signal.timeframe))
    return multiplier


def _kelly_inputs(signal: TradingSignal, meta_label: Any | None) -> tuple[float, float, bool]:
    win_rate = 0.5
    payoff = 2.0
    if meta_label is None or getattr(meta_label, "mode", "off") != "enforce":
        return win_rate, payoff, True
    probability = meta_label.probability(signal)
    if probability is None:
        return win_rate, payoff, False
    ratio = float(signal.risk_reward_ratio or 2.0)
    if ratio <= 0.0:
        ratio = 2.0
    return float(probability), ratio, True


def size_signal_for(
    signal: TradingSignal,
    portfolio: Any,
    risk_manager: Any,
    prices: dict[str, float],
    portfolio_risk: Any | None = None,
    meta_label: Any | None = None,
    regime_multiplier: float = 1.0,
    event_veto: Any | None = None,
) -> tuple[float, str]:
    entry = float(signal.entry_price or 0.0)
    if entry <= 0:
        return 0.0, "invalid_entry"
    try:
        equity = float(portfolio.equity(prices))
        exposure = float(portfolio.exposure_pct(prices))
        open_count = len(portfolio.positions)
    except Exception as exc:
        logger.warning(f"Portfolio sizing inputs unavailable for {signal.symbol}: {exc}")
        return 0.0, "portfolio_unavailable"
    volatility_pct = float((signal.market_context or {}).get("volatility") or 0.0)
    win_rate, payoff, meta_available = _kelly_inputs(signal, meta_label)
    if not meta_available:
        return 0.0, "meta:unavailable"
    decision = risk_manager.evaluate(
        signal,
        equity,
        exposure,
        open_count,
        current_vol_pct=volatility_pct,
        win_rate=win_rate,
        payoff=payoff,
    )
    if not decision.allowed or decision.position_size <= 0:
        return 0.0, str(decision.reason or "risk_rejected")
    size = float(decision.position_size)
    if regime_multiplier != 1.0:
        size *= float(regime_multiplier)
    if event_veto is not None and getattr(event_veto, "mode", "off") == "enforce":
        base = signal.symbol.split("/")[0].upper()
        if base in event_veto.snapshot():
            return 0.0, "llm:event_veto"
    if portfolio_risk is None or portfolio_risk.config.mode == "off":
        return size, "ok"
    side_sign = 1.0 if signal.signal_type == SignalType.BUY else -1.0
    resolved = portfolio_risk.cached(portfolio_risk.execution_key())
    if resolved is None:
        if portfolio_risk.config.mode == "enforce":
            logger.warning(
                f"portfolio_view_unavailable: {signal.symbol}-{signal.timeframe} "
                "has no built portfolio risk view"
            )
            metrics.record_portfolio_decision("corr_unavailable")
            return 0.0, "portfolio:corr_unavailable"
        metrics.record_portfolio_decision("shadow")
        return size, "ok"
    view, derived = resolved
    scale, reason = portfolio_risk.check_entry_with_view(
        signal.symbol,
        side_sign,
        size,
        entry,
        portfolio,
        equity,
        view,
        derived,
    )
    if portfolio_risk.config.mode == "shadow":
        logger.info(
            "portfolio_risk_shadow: "
            f"symbol={signal.symbol} timeframe={signal.timeframe} "
            f"k={scale} binding={reason} would_reject={scale <= 0.0}"
        )
        metrics.record_portfolio_decision("shadow")
        return size, "ok"
    if scale <= 0.0:
        logger.warning(
            f"portfolio_risk_reject: symbol={signal.symbol} "
            f"timeframe={signal.timeframe} check={reason}"
        )
        metrics.record_portfolio_decision(
            "corr_unavailable" if reason == "corr_unavailable" else "rejected"
        )
        return 0.0, f"portfolio:{reason}"
    metrics.record_portfolio_decision("ok")
    return size * scale, "ok"


def _frame_candles(frame: pd.DataFrame | None) -> list[dict[str, Any]]:
    if frame is None or frame.empty:
        return []
    candles: list[dict[str, Any]] = []
    has_timestamp_column = "timestamp" in frame.columns
    for index, row in frame.iterrows():
        moment = _utc_moment(index)
        if moment is None and has_timestamp_column:
            moment = _utc_moment(row["timestamp"])
        if moment is None:
            continue
        try:
            high = float(row["high"])
            low = float(row["low"])
        except (KeyError, TypeError, ValueError):
            continue
        try:
            close = float(row["close"])
        except (KeyError, TypeError, ValueError):
            close = None
        candles.append({"timestamp": moment, "high": high, "low": low, "close": close})
    return candles


def _build_exchange_service(config_manager: ConfigManager):
    try:
        from trading.exchanges.errors import ExchangeConfigError
        from trading.exchanges.execution_service import ExchangeExecutionService
        from trading.exchanges.factory import build_gateway
        from trading.exchanges.gate_inputs import load_exchange_settings, parse_bool
        from trading.exchanges.permissions import verify_key_permissions
        from trading.live_ledger import LiveLedger
    except ImportError as exc:
        logger.error(f"Exchange service unavailable: {exc}")
        return None
    try:
        settings = load_exchange_settings(config_manager)
        execution_dry_run = parse_bool(
            config_manager.get("execution_dry_run", True), "execution_dry_run"
        )
    except ExchangeConfigError as exc:
        logger.error(f"Exchange configuration is invalid; exchanges are disabled: {exc}")
        return None
    if not settings.enabled:
        return None
    ledger = LiveLedger(settings.ledger_path)

    def gateway_factory(spec, sandbox, credentials):
        return build_gateway(spec, sandbox, credentials, timeout_ms=settings.request_timeout_ms)

    async def permission_check(spec):
        from trading.exchanges.credentials import load_exchange_credentials

        credentials = load_exchange_credentials(spec, settings.sandbox)
        gateway = gateway_factory(spec, settings.sandbox, credentials)
        try:
            ok, reason = await verify_key_permissions(gateway, spec)
        finally:
            await gateway.close()
        if not ok:
            logger.warning(f"Key permissions not verified for {spec.exchange_id}: {reason}")
        return ok

    return ExchangeExecutionService(
        settings=settings,
        ledger=ledger,
        gateway_factory=gateway_factory,
        execution_dry_run=execution_dry_run,
        permission_check=permission_check,
    )


def _build_feature_store(config_manager: ConfigManager):
    if not bool(config_manager.get("feature_store_enabled", False)):
        return None
    from features.feature_store import FeatureStore

    return FeatureStore(
        path=config_manager.get(
            "feature_store_path", ConfigManager.DEFAULT_CONFIG["feature_store_path"]
        )
    )


def _build_execution_cost(config_manager: ConfigManager) -> ExecutionCostV3 | None:
    version = str(config_manager.get("execution_model_version", "v2")).strip().lower()
    if version != "v3":
        return None
    defaults = ConfigManager.DEFAULT_CONFIG["paper_cost_model"]
    profile = cost_profile_from_config(config_manager.get("paper_cost_model"), defaults)
    return ExecutionCostV3(
        profile=profile,
        impact_coefficient_k=float(config_manager.get("impact_coefficient_k", 1.0)),
        funding_accrual_enabled=bool(config_manager.get("funding_accrual_enabled", True)),
    )


def _build_orderbook_recorder(config_manager: ConfigManager, provider: Any) -> Any | None:
    if not bool(config_manager.get("orderbook_recorder_enabled", False)):
        return None
    from trading.orderbook_recorder import OrderbookRecorder

    return OrderbookRecorder(provider, config_manager)


async def create_trading_stack(
    config_manager: ConfigManager | None = None,
    resource_manager: ResourceManager | None = None,
) -> tuple[ConfigManager, ResourceManager, MarketDataProvider, "TradingService"]:
    config_manager = config_manager or ConfigManager()
    resource_manager = resource_manager or ResourceManager()

    configure_rate_limits(config_manager.get_rate_limits())

    market_data_provider = MarketDataProvider(
        resource_manager=resource_manager, config_manager=config_manager
    )
    await market_data_provider.initialize()

    if config_manager.get("ohlcv_prewarm_enabled", False):
        from common.constants import SYMBOLS, TIME_FRAMES

        await market_data_provider.prewarm_ohlcv_store(
            SYMBOLS,
            TIME_FRAMES,
            limit=int(config_manager.get("ohlcv_prewarm_limit", 1000)),
        )

    trading_service = TradingService(
        market_data_provider=market_data_provider,
        config_manager=config_manager,
        resource_manager=resource_manager,
        exchange_service=_build_exchange_service(config_manager),
        feature_store=_build_feature_store(config_manager),
        portfolio_risk=PortfolioRiskService(config_manager, market_data_provider),
        orderbook_recorder=_build_orderbook_recorder(config_manager, market_data_provider),
    )
    await trading_service.initialize()

    return config_manager, resource_manager, market_data_provider, trading_service


class TradingService(ModelDataProvider):
    performance_ledger: PaperLedger | None = None
    _performance_ledger_enabled: bool = False
    _paper_positions_error: str | None = None

    def __init__(
        self,
        market_data_provider: MarketDataProvider,
        config_manager: ConfigManager,
        resource_manager: ResourceManager,
        exchange_service: Any | None = None,
        feature_store: Any | None = None,
        portfolio_risk: Any | None = None,
        orderbook_recorder: Any | None = None,
        clock: Callable[[], datetime] | None = None,
    ):
        self.market_data_provider = market_data_provider
        self.config_manager = config_manager
        self.resource_manager = resource_manager
        self.exchange_service = exchange_service
        self.invalid_symbols: set[str] = set()
        self._initialized = False
        self._clock = clock

        self.last_errors: int = 0

        self._redis_client = getattr(resource_manager, "_redis_client", None)

        self.model_manager = ModelManager(
            data_provider=self,
            redis_client=self._redis_client,
            model_path=self.config_manager.get("model_path", "models"),
            auto_train_on_predict=self.config_manager.get("model_auto_train_on_predict", False),
            config_manager=self.config_manager,
        )

        self.learner = ModelLearner(
            model_manager=self.model_manager,
            data_provider=self,
            config_manager=self.config_manager,
        )
        self.learner.feature_store = feature_store
        self.learning_alerts = AlertBuffer()
        self.learner.alert_sink = self.learning_alerts

        self.trace_recorder = PredictionTraceRecorder(
            directory=str(self.config_manager.get("prediction_trace_dir", "runs/feature_vectors")),
            enabled=bool(self.config_manager.get("prediction_trace_enabled", False)),
        )

        self.regime_model = RegimeService(self.config_manager)

        self.signal_generator = SignalGenerator(
            data_provider=self.market_data_provider,
            model_manager=self.model_manager,
            config_manager=self.config_manager,
            trace_recorder=self.trace_recorder,
            feature_store=feature_store,
            regime_model=self.regime_model,
        )

        self.multi_tf_analyzer = MultiTimeframeAnalyzer(
            market_data_provider=market_data_provider,
            config_manager=self.config_manager,
        )
        risk_cfg = build_risk_config(self.config_manager)
        self.risk_manager = RiskManager(risk_cfg)
        self.portfolio_risk_config = build_portfolio_risk_config(self.config_manager)
        self.portfolio_risk = portfolio_risk
        if portfolio_risk is not None:
            portfolio_risk.set_config(self.portfolio_risk_config)
        self.portfolio = PortfolioManager(float(self.config_manager.get("initial_cash", 10000.0)))
        self.paper_engine = PaperTradingEngine(
            portfolio=self.portfolio,
            risk_manager=self.risk_manager,
            fee_rate=float(
                self.config_manager.get(
                    "paper_fee_rate", ConfigManager.DEFAULT_CONFIG["paper_fee_rate"]
                )
            ),
            slippage_rate=float(
                self.config_manager.get(
                    "paper_slippage_rate", ConfigManager.DEFAULT_CONFIG["paper_slippage_rate"]
                )
            ),
            cost_profile=build_cost_profile(self.config_manager),
            execution_cost=_build_execution_cost(self.config_manager),
        )
        self.execution_engine = ExecutionEngine(
            adapter=ExchangeAdapter(
                dry_run=bool(self.config_manager.get("execution_dry_run", True))
            )
        )
        self.orderbook_recorder = orderbook_recorder
        self.signal_tracker = SignalTracker(
            ttl_days=int(self.config_manager.get("signal_history_ttl_days", 30)),
            max_entries=int(self.config_manager.get("signal_history_max_entries", 5000)),
        )
        self.meta_label_service = MetaLabelService(
            self.config_manager,
            self.config_manager.get(
                "feature_store_path", ConfigManager.DEFAULT_CONFIG["feature_store_path"]
            ),
        )
        self.event_veto = EventVetoService(
            self.config_manager,
            [str(symbol) for symbol in self.config_manager.get("symbols", [])],
        )
        self.llm_client = LlmClient(SecretsManager(), self.config_manager)
        self.event_extractor = EventExtractor(self.llm_client, self.config_manager)
        self.performance_ledger = PaperLedger()
        self._performance_ledger_enabled = bool(
            self.config_manager.get("performance_ledger_enabled", False)
        )
        self._cycle_log = logger.bind(run_id=uuid.uuid4().hex[:12])
        self._run_id = ""
        self._paper_barriers: dict[str, tuple[float, float]] = {}
        self._paper_positions_ready = False
        self._paper_positions_error = None

    def _log(self):
        return self._cycle_log

    async def initialize(self) -> None:
        if self._initialized:
            return
        try:
            redis_client = await self.resource_manager.get_redis_client()
        except Exception as e:
            logger.opt(exception=True).debug(f"Redis unavailable, continuing without cache: {e}")
            redis_client = None
        self._redis_client = redis_client
        self.model_manager.redis_client = redis_client
        self.multi_tf_analyzer.redis = redis_client
        await self.rehydrate_paper_positions()
        if self.signal_generator.feature_store is not None:
            try:
                await self.signal_generator.feature_store.initialize()
            except Exception as e:
                logger.warning(f"Feature store unavailable: {e}")
                self.signal_generator.feature_store = None
                self.learner.feature_store = None
        self._initialized = True

    async def get_data_for_model(
        self, symbol: str, timeframe: str, for_prediction: bool = False
    ) -> pd.DataFrame | None:
        limit_map = self.config_manager.get(
            "model_data_limits",
            {"1h": 2000, "4h": 1500, "1d": 1000, "1w": 500, "1M": 300},
        )
        limit = limit_map.get(timeframe, 2000)

        if for_prediction:
            limit = min(limit, self.config_manager.get("model_prediction_limit", 300))

        try:
            data = await self.market_data_provider.fetch_ohlcv_data(symbol, timeframe, limit=limit)
            if data is None or data.empty or len(data) < 200:
                logger.warning(f"Insufficient data for model operations for {symbol}-{timeframe}.")
                return None
            return data
        except Exception as e:
            logger.error(f"Failed to fetch data for model for {symbol}-{timeframe}: {e}")
            return None

    async def analyze_symbol(self, symbol: str, timeframe: str) -> TradingSignal | None:
        if symbol in self.invalid_symbols:
            self._log().debug(f"Skipping analysis for invalid symbol: {symbol}")
            return None

        self._log().info(f"Analyzing {symbol} on {timeframe} timeframe...")
        try:
            min_data_points = LONG_TERM_CONFIG.get("min_data_points", {})
            limit = min_data_points.get(timeframe, 600)
            ohlcv_data = await self.market_data_provider.fetch_ohlcv_data(
                symbol, timeframe, limit=limit
            )

            if ohlcv_data is None or ohlcv_data.empty:
                self._log().warning(f"No OHLCV data for {symbol}-{timeframe}")
                return None

            signal = await self.signal_generator.generate_signal(symbol, timeframe, ohlcv_data)

            if signal:
                metrics.record_candidate(signal.symbol, signal.timeframe)
                signal_id = make_signal_id(
                    signal.symbol,
                    signal.timeframe,
                    signal.timestamp,
                    signal.signal_type.value,
                )
                signal_log = self._log().bind(signal_id=signal_id)
                (
                    multi_tf_score,
                    _,
                    direction_conflict,
                ) = await self.multi_tf_analyzer.get_confirmation_score(
                    symbol, timeframe, signal.signal_type, ohlcv_data
                )
                if multi_tf_score < 0.3 or direction_conflict:
                    metrics.record_gate_rejection("multi_timeframe")
                    signal_log.info(
                        f"Signal for {symbol}-{timeframe} rejected due to multi-timeframe conflict."
                    )
                    return None

                if not self._passes_quality_gates(signal):
                    metrics.record_gate_rejection("quality_gates")
                    signal_log.info(f"Signal for {symbol}-{timeframe} rejected by quality gates.")
                    return None

                signal_log.info(
                    f"Generated signal for {symbol} on {timeframe}: "
                    f"{signal.signal_type.value} "
                    f"with confidence {signal.confidence_score:.2f}"
                )

                try:
                    await self.signal_tracker.record_if_absent(
                        signal_id,
                        {
                            "symbol": signal.symbol,
                            "timeframe": signal.timeframe,
                            "signal_type": signal.signal_type.value,
                            "confidence": signal.confidence_score,
                            "entry": signal.entry_price,
                            "stop": signal.stop_loss,
                            "target": signal.exit_price,
                            "created_at": datetime.now(UTC).isoformat(),
                            "candle_time": signal.timestamp.isoformat(),
                            "threshold_used": signal.threshold_used,
                            "threshold_regime": signal.threshold_regime,
                            "hmm_state": signal.hmm_state,
                        },
                    )
                except Exception as e:
                    signal_log.debug(f"Signal tracking skipped: {e}")
                return signal

            return None
        except InvalidSymbolError:
            self._log().warning(f"Symbol {symbol} is invalid. Adding to ignore list.")
            self.invalid_symbols.add(symbol)
            return None
        except Exception as e:
            self._log().bind(symbol=symbol, timeframe=timeframe).opt(exception=e).error(
                f"Signal analysis failed for {symbol} on {timeframe}: {e}"
            )
            raise

    def _partition_results(self, results) -> list[TradingSignal]:
        signals = [res for res in results if isinstance(res, TradingSignal)]
        errors = [res for res in results if isinstance(res, Exception)]
        self.last_errors = len(errors)
        for err in errors:
            self._log().opt(exception=err).error(f"Signal generation failed: {err}")
        return signals

    def _passes_quality_gates(self, signal: TradingSignal) -> bool:
        gate_config = build_gate_config(self._profile_get(), signal.timeframe)
        strength = signal.market_context.get("trend_strength")
        strength_name = getattr(strength, "value", strength)
        strength_name = str(strength_name).upper() if strength_name else "WEAK"

        min_surge = LONG_TERM_CONFIG.get("min_volume_surge")
        ratio = (signal.volume_analysis or {}).get("volume_ratio")
        surge: float | None = None
        if min_surge is not None and ratio is not None:
            try:
                surge = float(ratio)
            except (TypeError, ValueError):
                surge = None

        draft = SignalDraft(
            symbol=signal.symbol,
            timeframe=signal.timeframe,
            side=signal.signal_type.value,
            timestamp=signal.timestamp,
            entry=signal.entry_price,
            stop=signal.stop_loss,
            target=signal.exit_price,
            confidence=signal.confidence_score,
        )
        reason = quality_gate_reason(draft, gate_config, strength_name, surge)
        if reason is not None:
            logger.debug(f"Gate {reason.value}: {signal.symbol}-{signal.timeframe} rejected.")
            return False

        min_ml_conf = LONG_TERM_CONFIG.get("min_ml_confidence", 0.0)
        ml_conf = getattr(signal, "ml_confidence", None)
        if ml_conf is not None and min_ml_conf:
            try:
                conf = float(ml_conf)
                if conf > 1.0:
                    conf /= 100.0
                if 0.0 < conf < float(min_ml_conf):
                    logger.debug(
                        f"Gate ml confidence: {conf:.3f} < {min_ml_conf} "
                        f"for {signal.symbol}-{signal.timeframe}"
                    )
                    return False
            except (TypeError, ValueError):
                pass

        return True

    async def run_analysis_for_all_symbols(self) -> list[TradingSignal]:
        self._cycle_log = logger.bind(run_id=uuid.uuid4().hex[:12])
        self._run_id = "cycle-" + uuid.uuid4().hex[:12]
        await self.signal_generator.begin_run_cycle()
        try:
            signals = await self._run_analysis_cycle_all()
        finally:
            await self.signal_generator.end_run_cycle()
        self._schedule_learning(self._analysis_timeframes())
        return signals

    def _profile_get(self):
        return chained_getter(self.config_manager, LONG_TERM_CONFIG.get)

    async def _apply_event_veto(self, ranked_signals: list[TradingSignal]) -> list[TradingSignal]:
        service = self.event_veto
        if service is None or service.mode == "off" or not ranked_signals:
            return ranked_signals
        try:
            blocked = await service.blocked_assets()
        except Exception as exc:
            logger.warning(f"Event veto lookup failed: {exc}")
            if service.mode == "enforce":
                return []
            return ranked_signals
        if not blocked:
            service.remember({})
            return ranked_signals
        service.remember(blocked)
        kept: list[TradingSignal] = []
        for signal in ranked_signals:
            base = signal.symbol.split("/")[0].upper()
            if base in blocked:
                if service.mode == "shadow":
                    logger.info(
                        "event_veto_shadow: "
                        f"symbol={signal.symbol} timeframe={signal.timeframe} "
                        f"event={blocked[base]}"
                    )
                else:
                    logger.info(
                        "event_veto_reject: "
                        f"symbol={signal.symbol} timeframe={signal.timeframe} "
                        f"reason=llm:event_veto event={blocked[base]}"
                    )
                continue
            kept.append(signal)
        return kept

    async def _apply_meta_label_ranking(
        self, ranked_signals: list[TradingSignal]
    ) -> list[TradingSignal]:
        service = self.meta_label_service
        if service is None or service.mode == "off" or not ranked_signals:
            return ranked_signals
        await service.prime(ranked_signals)
        if service.mode == "shadow":
            for signal in ranked_signals:
                probability = service.probability(signal)
                if probability is None:
                    continue
                logger.info(
                    "meta_label_shadow: "
                    f"symbol={signal.symbol} timeframe={signal.timeframe} "
                    f"probability={probability:.4f} threshold={service.threshold:.4f} "
                    f"would_drop={probability < service.threshold}"
                )
            return ranked_signals
        kept: list[TradingSignal] = []
        dropped: list[TradingSignal] = []
        for signal in ranked_signals:
            probability = service.probability(signal)
            model_ready = service.has_model(signal.symbol, signal.timeframe)
            if not model_ready or probability is None:
                dropped.append(signal)
                logger.warning(
                    "meta_label_reject: "
                    f"symbol={signal.symbol} timeframe={signal.timeframe} reason=meta:unavailable"
                )
                continue
            if probability < service.threshold:
                dropped.append(signal)
                logger.info(
                    "meta_label_reject: "
                    f"symbol={signal.symbol} timeframe={signal.timeframe} "
                    f"reason=meta:low_probability probability={probability:.4f}"
                )
                continue
            kept.append(signal)
        if not kept:
            logger.warning("meta_label_reject: every candidate dropped in enforce ranking")
        return kept

    def _analysis_timeframes(self) -> list[str]:
        focus_timeframes = self._profile_get()("focus_timeframes", ["1d", "1w", "1M"])
        all_timeframes = self.config_manager.get("timeframes", [])
        return [tf for tf in all_timeframes if tf in focus_timeframes] or all_timeframes

    def _schedule_learning(self, timeframes: list[str]) -> None:
        if self.learner is None:
            return
        for symbol in self.config_manager.get("symbols", []):
            for timeframe in timeframes:
                self.learner.request(symbol, timeframe)

    async def _run_analysis_cycle_all(self) -> list[TradingSignal]:
        try:
            await self.reconcile_pending_signals()
        except Exception as e:
            logger.debug(f"Pending-signal reconciliation skipped: {e}")

        symbols = self.config_manager.get("symbols", [])
        timeframes_to_use = self._analysis_timeframes()

        tasks = [self.analyze_symbol(s, tf) for s in symbols for tf in timeframes_to_use]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        signals = self._partition_results(results)

        if not signals:
            if self.last_errors:
                logger.warning(
                    f"No signals: {self.last_errors} analysis task(s) failed "
                    "in this cycle (distinct from 'no signal')."
                )
            else:
                logger.info("No signals generated in this analysis cycle")
            return []

        return await self._select_candidates(signals)

    async def _select_candidates(self, signals: list[TradingSignal]) -> list[TradingSignal]:
        if not signals:
            return []

        ranked_signals = SignalRanking.rank_signals(signals)

        ranked_signals = await self._apply_portfolio_ranking(ranked_signals)

        ranked_signals = await self._apply_meta_label_ranking(ranked_signals)

        ranked_signals = await self._apply_event_veto(ranked_signals)

        per_tf_cap = self.config_manager.get("max_signals_per_timeframe", 1)
        try:
            per_tf_cap = max(1, int(per_tf_cap))
        except (TypeError, ValueError):
            per_tf_cap = 1
        seen_per_tf: dict = {}
        capped_signals = []
        for sig in ranked_signals:
            count = seen_per_tf.get(sig.timeframe, 0)
            if count < per_tf_cap:
                capped_signals.append(sig)
                seen_per_tf[sig.timeframe] = count + 1

        max_signals = self._profile_get()("max_signals_per_run", 3)
        try:
            max_signals = max(1, int(max_signals))
        except (TypeError, ValueError):
            max_signals = 3
        final_signals = capped_signals[:max_signals]

        if self.portfolio_risk is not None and self.portfolio_risk.config.mode == "shadow":
            for signal in final_signals:
                await self.size_signal(signal)

        if final_signals:
            self._log().info(
                f"Selected {len(final_signals)} top quality long-term signals "
                f"from {len(signals)} candidates."
            )
            for i, sig in enumerate(final_signals, 1):
                metrics.record_signal(sig.symbol, sig.timeframe, sig.signal_type.value)
                self._log().info(
                    f"  #{i}: {sig.symbol} {sig.timeframe} {sig.signal_type.value.upper()} "
                    f"(Confidence: {sig.confidence_score:.1f}%, R/R: {sig.risk_reward_ratio:.2f}, "
                    f"Rank Score: {SignalRanking.calculate_signal_score(sig):.2f})"
                )
        else:
            self._log().info("No signals met the final quality criteria.")

        return final_signals

    async def run_paper_candidates(
        self, timeframes: list[str] | None = None
    ) -> list[TradingSignal]:
        signals = await self.run_quick_analysis(timeframes)
        self._run_id = "paper-" + uuid.uuid4().hex[:12]
        return await self._select_candidates(signals)

    async def run_quick_analysis(self, timeframes: list[str] | None = None) -> list[TradingSignal]:
        self._cycle_log = logger.bind(run_id=uuid.uuid4().hex[:12])
        await self.signal_generator.begin_run_cycle()
        try:
            signals = await self._run_quick_analysis_cycle(timeframes)
        finally:
            await self.signal_generator.end_run_cycle()
        self._schedule_learning(timeframes or ["1h"])
        return signals

    async def _run_quick_analysis_cycle(self, timeframes: list[str] | None) -> list[TradingSignal]:
        try:
            await self.reconcile_pending_signals()
        except Exception as e:
            logger.debug(f"Pending-signal reconciliation skipped: {e}")

        symbols = self.config_manager.get("symbols", [])
        timeframes_to_run = timeframes or ["1h"]

        tasks = [self.analyze_symbol(symbol, tf) for symbol in symbols for tf in timeframes_to_run]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        return self._partition_results(results)

    async def reconcile_pending_signals(self) -> int:
        expired = await self.signal_tracker.get_pending_expired()
        resolved_count = 0
        if expired:
            now = datetime.now(UTC)
            for item in expired:
                try:
                    if await self._settle_expired(item, now):
                        resolved_count += 1
                except ValueError as e:
                    logger.error(f"Signal reconciliation failed: {e}")
                except Exception as e:
                    logger.debug(f"Signal reconciliation skipped: {e}")

            if resolved_count:
                logger.info(f"Reconciled {resolved_count} expired pending signal(s).")
        await self._label_pending_features()
        return resolved_count

    async def _closed_candles(self, symbol: str, timeframe: str) -> pd.DataFrame | None:
        now = self._utc_now()
        duration = candle_duration(timeframe)
        limit_map = self.config_manager.get("model_data_limits", {})
        lookback = max(int(limit_map.get(timeframe, 500)), 10)
        frame = await self.market_data_provider.fetch_ohlcv_data(symbol, timeframe, limit=lookback)
        if frame is None or frame.empty:
            return frame
        keep: list[bool] = []
        for index in frame.index:
            moment = _utc_moment(index)
            keep.append(moment is not None and moment + duration <= now)
        return frame.loc[keep]

    async def _label_pending_features(self) -> None:
        config = getattr(self, "config_manager", None)
        if config is None or not bool(config.get("feature_store_enabled", False)):
            return
        store = getattr(getattr(self, "signal_generator", None), "feature_store", None)
        if store is None:
            return
        try:
            pairs = await store.pending_pairs()
        except Exception as exc:
            logger.warning(f"Feature labeling skipped: {exc}")
            return
        for symbol, timeframe in pairs:
            try:
                candles = await self._closed_candles(symbol, timeframe)
                await store.label_pending(symbol, timeframe, candles)
            except Exception as exc:
                logger.warning(f"Feature labeling failed for {symbol}-{timeframe}: {exc}")

    async def _settle_expired(self, item: dict[str, Any], now: datetime | None = None) -> bool:
        signal_id = item["signal_id"]
        signal_log = self._log().bind(signal_id=signal_id)
        details = item["details"]
        symbol = details.get("symbol")
        timeframe = details.get("timeframe")
        entry = details.get("entry")
        if not symbol or not timeframe or entry is None:
            signal_log.debug("Reconciliation skipped (missing fields).")
            return False
        created_at = SignalTracker._extract_created_at(signal_id, details)
        expiry_hours = SIGNAL_EXPIRY_BY_TIMEFRAME.get(timeframe)
        moment = now if now is not None else datetime.now(UTC)
        resolution = await self._resolve_signal_outcome(
            symbol, timeframe, details, created_at, expiry_hours, now=moment
        )
        if resolution is None:
            signal_log.debug("Reconciliation skipped (incomplete levels).")
            return False
        if self._performance_ledger_enabled:
            stored = await self._store_resolution(
                signal_id, symbol, timeframe, details, created_at, resolution
            )
            if not stored:
                return False
        event = event_from_resolution(signal_id, resolution)
        if event is not None:
            await self.signal_tracker.set_outcome_event(signal_id, event)
        await self._sync_tracker(signal_id, symbol, timeframe, details, resolution)
        return True

    async def watch_outcomes(self, policy: NotificationPolicy, now: datetime) -> WatchReport:
        open_signals = await self.signal_tracker.open_signals(now, policy.since)
        groups: dict[tuple[str, str], list[OpenSignal]] = {}
        for signal in open_signals:
            if signal.timeframe in policy.timeframes:
                groups.setdefault((signal.symbol, signal.timeframe), []).append(signal)
        semaphore = asyncio.Semaphore(policy.concurrency)
        results = await asyncio.gather(
            *(
                self._watch_group(symbol, timeframe, items, now, semaphore)
                for (symbol, timeframe), items in groups.items()
            ),
            return_exceptions=True,
        )
        detected = sum(result for result in results if isinstance(result, int))
        failed = sum(1 for result in results if isinstance(result, BaseException))
        settled = await self.reconcile_pending_signals()
        return WatchReport(detected, len(groups), failed, settled)

    async def _watch_group(
        self,
        symbol: str,
        timeframe: str,
        items: list[OpenSignal],
        now: datetime,
        semaphore: asyncio.Semaphore,
    ) -> int:
        async with semaphore:
            duration = candle_duration(timeframe)
            oldest = min(item.created_at for item in items)
            try:
                frame = await self.market_data_provider.fetch_ohlcv_range(
                    symbol, timeframe, oldest, now
                )
            except ValueError:
                logger.warning(f"Outcome watch window invalid for {symbol}-{timeframe}.")
                return 0
            except Exception as e:
                logger.error(f"Outcome watch fetch failed for {symbol}-{timeframe}: {e}")
                raise
            candles = _frame_candles(frame)
            if not candles:
                logger.debug(f"Outcome watch found no candles for {symbol}-{timeframe}.")
                return 0
            detected = 0
            for signal in items:
                hit = observe_signal_barrier(
                    candles,
                    signal.side,
                    signal.stop,
                    signal.target,
                    signal.created_at,
                    now,
                    duration,
                )
                if hit is None:
                    continue
                event = event_from_resolution(signal.signal_id, hit)
                if event is not None and await self.signal_tracker.set_outcome_event(
                    signal.signal_id, event
                ):
                    metrics.record_outcome_event(event.kind)
                    detected += 1
            return detected

    async def _resolve_signal_outcome(
        self,
        symbol: str,
        timeframe: str,
        details: dict[str, Any],
        created_at: datetime | None,
        expiry_hours: float | None,
        *,
        now: datetime,
    ) -> Resolution | None:
        if created_at is None or not expiry_hours:
            return None
        try:
            entry = float(details.get("entry"))
            stop = float(details.get("stop"))
            target = float(details.get("target"))
        except (TypeError, ValueError):
            return None
        signal_type = str(details.get("signal_type", "")).lower()
        if signal_type not in ("buy", "sell"):
            return None

        duration = candle_duration(timeframe)
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        window_end = created_at + timedelta(hours=expiry_hours)
        try:
            frame = await self.market_data_provider.fetch_ohlcv_range(
                symbol, timeframe, created_at, window_end
            )
        except Exception as e:
            logger.debug(f"Resolution candles fetch failed: {e}")
            frame = None
        candles = _frame_candles(frame)
        duration_value: timedelta | list[timedelta] = duration
        if timeframe == "1M" and candles:
            window_timestamps = sorted(
                {
                    candle["timestamp"]
                    for candle in candles
                    if created_at <= candle["timestamp"] <= window_end
                }
            )
            minute_durations, _source = durations_from_timestamps(
                window_timestamps, duration.total_seconds() / 60.0
            )
            duration_value = [timedelta(minutes=minutes) for minutes in minute_durations]
        if not candles:
            if now < window_end:
                return None
            return resolve_signal_outcome(
                [],
                signal_type,
                entry,
                stop,
                target,
                created_at=created_at,
                expiry_hours=expiry_hours,
                candle_duration=duration_value,
            )
        return resolve_signal_outcome(
            candles,
            signal_type,
            entry,
            stop,
            target,
            created_at=created_at,
            expiry_hours=expiry_hours,
            candle_duration=duration_value,
        )

    async def _store_resolution(
        self,
        signal_id: str,
        symbol: str,
        timeframe: str,
        details: dict[str, Any],
        created_at: datetime,
        resolution: Resolution,
    ) -> bool:
        ledger = self.performance_ledger
        if ledger is None:
            logger.error(f"Performance ledger is unavailable for {signal_id}")
            return False
        if await ledger.has_resolution(signal_id):
            return True
        if resolution.entry_quote_volume is None and resolution.exit_price is not None:
            raise ValueError(f"resolution {signal_id} is missing its entry quote volume")
        record = ResolutionRecord(
            signal_id=signal_id,
            symbol=symbol,
            timeframe=timeframe,
            side=str(details.get("signal_type", "")).lower(),
            entry=float(details.get("entry")),
            stop=float(details.get("stop")),
            target=float(details.get("target")),
            created_at=created_at,
            exit_at=resolution.exit_at,
            exit_price=resolution.exit_price,
            exit_reason=resolution.exit_reason,
            candles_used=resolution.candles_used,
            resolver_version=RESOLVER_VERSION,
            entry_quote_volume=resolution.entry_quote_volume,
        )
        try:
            entry_state = details.get("hmm_state")
            if entry_state:
                hmm_state = str(entry_state)
                hmm_source = "entry"
            else:
                hmm_state = None
                hmm_source = "legacy"
            return await ledger.record_resolution(record, hmm_state, hmm_state_source=hmm_source)
        except Exception as e:
            logger.error(f"Performance ledger write failed for {signal_id}: {e}")
            return False

    async def _sync_tracker(
        self,
        signal_id: str,
        symbol: str,
        timeframe: str,
        details: dict[str, Any],
        resolution: Resolution,
    ) -> None:
        resolved_at = datetime.now(UTC).isoformat()
        if resolution.exit_reason == "no_data":
            await self.signal_tracker.update_resolution_details(
                signal_id,
                {"resolution_status": "no_data", "resolved_at": resolved_at},
            )
            return
        success = self._tracker_outcome(details, resolution)
        await self.signal_tracker.resolve(
            signal_id,
            success,
            {
                "resolved_price": resolution.exit_price,
                "resolution_source": "live_reconciliation",
                "resolved_at": resolved_at,
                "resolution_status": resolution.exit_reason,
            },
        )
        metrics.record_resolution(success)
        await self._record_live_calibration(symbol, timeframe, details, success)

    @staticmethod
    def _tracker_outcome(details: dict[str, Any], resolution: Resolution) -> bool:
        if resolution.exit_reason == "target":
            return True
        if resolution.exit_reason == "stop":
            return False
        exit_price = float(resolution.exit_price or 0.0)
        entry = float(details.get("entry"))
        if str(details.get("signal_type", "")).lower() == "sell":
            return exit_price < entry
        return exit_price > entry

    @staticmethod
    def _normalize_confidence_0_100(confidence: Any) -> float:
        return normalize_confidence(confidence)

    async def _record_live_calibration(
        self, symbol: str, timeframe: str, details: dict[str, Any], success: bool
    ) -> None:
        try:
            confidence = self._normalize_confidence_0_100(details.get("confidence", 0.0))
            if confidence > 0:
                for model_type in ("lstm", "xgboost"):
                    try:
                        await self.model_manager.record_signal_performance(
                            model_type, symbol, timeframe, confidence, success
                        )
                    except Exception as e:
                        logger.debug(f"Calibration flush skipped: {e}")

            regime = str(details.get("threshold_regime") or "")
            vol_regime, _, hurst_range = regime.partition("|")
            threshold = float(details.get("threshold_used", 0.0) or 0.0)
            if vol_regime and hurst_range and threshold > 0:
                self.signal_generator.threshold_manager.record_performance(
                    vol_regime, hurst_range, threshold, success
                )
                await self.signal_generator.threshold_manager.flush()
        except (TypeError, ValueError, AttributeError) as e:
            logger.debug(f"Live calibration feedback skipped: {e}")

    async def build_performance_report(self, as_of: datetime) -> PerformanceReport:
        ledger = self.performance_ledger
        if ledger is None:
            return performance_report.build_performance_report(
                [], build_performance_config(self.config_manager), as_of
            )
        return await build_performance_report_from_ledger(ledger, self.config_manager, as_of)

    def paper_execution_enabled(self) -> bool:
        return bool(
            self.config_manager.get(
                "paper_execution_enabled", ConfigManager.DEFAULT_CONFIG["paper_execution_enabled"]
            )
        )

    async def sizing_prices(self, signal: TradingSignal) -> dict[str, float] | None:
        candle = await self._last_closed_candle(signal.symbol, signal.timeframe)
        if candle is None:
            return None
        prices = {signal.symbol: float(candle["close"])}
        for position in self.portfolio.positions.values():
            if position.symbol == signal.symbol:
                continue
            mark = await self._mark_price(position.symbol, position.timeframe)
            if mark is None:
                return None
            prices[position.symbol] = mark
        return prices

    def _utc_now(self) -> datetime:
        clock = getattr(self, "_clock", None)
        moment = clock() if clock is not None else datetime.now(UTC)
        if moment.tzinfo is None:
            return moment.replace(tzinfo=UTC)
        return moment.astimezone(UTC)

    async def _refresh_risk_state(self, prices: dict[str, float]) -> str | None:
        ledger = self.performance_ledger
        if ledger is None:
            return "risk_state_unavailable"
        try:
            closed_rows = await ledger.load_closed_positions()
            snapshots = await ledger.load_equity_snapshots()
        except Exception as exc:
            logger.warning(f"Risk state unavailable: {exc}")
            return "risk_state_unavailable"
        try:
            initial_cash = float(self.portfolio.initial_cash)
            current_equity = float(self.portfolio.equity(prices))
        except Exception as exc:
            logger.warning(f"Portfolio sizing inputs unavailable: {exc}")
            return "portfolio_unavailable"
        now = self._utc_now()
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = day_start - timedelta(days=day_start.weekday())
        closes = sorted(
            (
                (
                    row["exit_at_utc"],
                    str(row["position_id"]),
                    float(row["pnl"]) - float(row.get("entry_fee", 0.0)),
                )
                for row in closed_rows
            ),
            key=lambda item: (item[0], item[1]),
        )
        day_start_equity = initial_cash + sum(
            net for exit_at, _, net in closes if exit_at < day_start
        )
        week_start_equity = initial_cash + sum(
            net for exit_at, _, net in closes if exit_at < week_start
        )
        if day_start_equity <= 0.0 or week_start_equity <= 0.0:
            return "risk_state_unavailable"
        daily_pnl = (
            100.0
            * sum(net for exit_at, _, net in closes if exit_at >= day_start)
            / day_start_equity
        )
        weekly_pnl = (
            100.0
            * sum(net for exit_at, _, net in closes if exit_at >= week_start)
            / week_start_equity
        )
        consecutive_losses = 0
        realized = initial_cash
        peak = initial_cash
        for _, _, net in closes:
            consecutive_losses = consecutive_losses + 1 if net < 0.0 else 0
            realized += net
            if realized > peak:
                peak = realized
        for snapshot in snapshots:
            if snapshot > peak:
                peak = snapshot
        if current_equity > peak:
            peak = current_equity
        self.risk_manager.update_state(peak, daily_pnl, weekly_pnl, consecutive_losses)
        return None

    async def _snapshot_equity(self, marks: dict[str, float]) -> None:
        ledger = self.performance_ledger
        if ledger is None:
            return
        resolved = dict(marks)
        for position in self.portfolio.positions.values():
            if position.symbol in resolved:
                continue
            mark = await self._mark_price(position.symbol, position.timeframe)
            if mark is not None:
                resolved[position.symbol] = mark
        rows = [
            {
                "symbol": position.symbol,
                "side": position.side.value,
                "quantity": position.quantity,
                "entry_price": position.entry_price,
            }
            for position in self.portfolio.positions.values()
        ]
        try:
            await ledger.snapshot_equity(self.portfolio.cash, rows, resolved)
        except Exception as exc:
            logger.warning(f"Equity snapshot failed: {exc}")

    async def size_signal(self, signal: TradingSignal) -> tuple[float, str]:
        if getattr(self, "_paper_positions_error", None) is not None:
            return 0.0, "portfolio_state_unavailable"
        meta_label = getattr(self, "meta_label_service", None)
        if meta_label is not None and getattr(meta_label, "mode", "off") != "off":
            await meta_label.prime([signal])
        if self.portfolio_risk is not None and self.portfolio_risk.config.mode != "off":
            await self.ensure_portfolio_risk_view()
        prices = await self.sizing_prices(signal)
        if prices is None:
            return 0.0, "no_mark_price"
        unavailable = await self._refresh_risk_state(prices)
        if unavailable is not None:
            return 0.0, unavailable
        return size_signal_for(
            signal,
            self.portfolio,
            self.risk_manager,
            prices,
            self.portfolio_risk,
            self.meta_label_service,
            _regime_multiplier(signal, self.regime_model),
            self.event_veto,
        )

    def meta_label_metrics(self) -> list[Any]:
        return list(getattr(self.meta_label_service, "cached_fits", list)())

    async def ensure_portfolio_risk_view(self) -> Any:
        service = self.portfolio_risk
        if service is None:
            return None
        return await service.view(service.execution_key())

    async def _latest_order_book(self, symbol: str) -> dict | None:
        recorder = self.orderbook_recorder
        if recorder is None:
            return None
        try:
            return await recorder.latest(symbol)
        except Exception as exc:
            logger.debug(f"Order book lookup failed for {symbol}: {exc}")
            return None

    async def _flush_fill_estimates(self) -> None:
        engine = self.paper_engine
        ledger = self.performance_ledger
        if engine is None or ledger is None:
            return
        pending = list(getattr(engine, "fill_estimates", []) or [])
        if not pending:
            return
        for estimate in pending:
            await ledger.record_fill_estimate(
                estimate["order_id"],
                estimate["symbol"],
                estimate["side"],
                estimate["quantity"],
                estimate["estimated_price"],
                estimate["estimated_slippage"],
                estimate["book_available"],
            )
            fill_price = estimate.get("fill_price")
            realized = estimate.get("realized_slippage")
            if fill_price is not None and realized is not None:
                await ledger.settle_fill_estimate(
                    estimate["order_id"], float(fill_price), float(realized)
                )
        engine.fill_estimates.clear()

    async def _apply_portfolio_ranking(
        self, ranked_signals: list[TradingSignal]
    ) -> list[TradingSignal]:
        service = self.portfolio_risk
        if service is None or service.config.mode == "off":
            return ranked_signals
        try:
            resolved = await service.resolve(self._run_id)
        except Exception as exc:
            logger.warning(f"portfolio_view_unavailable: {exc}")
            return ranked_signals
        if resolved is None:
            return ranked_signals
        view, derived = resolved
        prices = dict(zip(view.symbols, view.last_close, strict=True))
        for position in self.portfolio.positions.values():
            if position.symbol in prices:
                continue
            mark = await self._mark_price(position.symbol, position.timeframe)
            if mark is None:
                logger.warning(
                    f"portfolio_view_unavailable: no mark price for open position {position.symbol}"
                )
                return ranked_signals
            prices[position.symbol] = mark
        equity = float(self.portfolio.equity(prices))
        book_weights = service.book_weights(self.portfolio, view, equity, prices)
        budget_factors = service.budget_factors(book_weights, derived)
        diversified = SignalRanking.select_diversified(
            ranked_signals,
            derived.corr,
            derived.index,
            book_weights,
            budget_factors,
            service.config.correlation_penalty_weight,
        )
        if service.config.mode == "shadow":
            base_order = [signal.symbol for signal in ranked_signals[:10]]
            new_order = [signal.symbol for signal in diversified[:10]]
            if base_order != new_order:
                logger.info(
                    "portfolio_risk_shadow: event=ranking "
                    f"base={base_order} diversified={new_order}"
                )
            return ranked_signals
        return diversified

    async def execute_signal(self, signal: TradingSignal, mode: str = "paper") -> dict[str, Any]:
        if mode != "paper":
            return {"ok": False, "reason": "unsupported_mode"}
        if not self.paper_execution_enabled():
            return {"ok": False, "reason": "paper_execution_disabled"}
        if getattr(self, "_paper_positions_error", None) is not None:
            return {"ok": False, "reason": "portfolio_state_unavailable"}
        ledger = self.performance_ledger
        if ledger is None:
            return {"ok": False, "reason": "ledger_unavailable"}
        signal_id = make_signal_id(
            signal.symbol, signal.timeframe, signal.timestamp, signal.signal_type.value
        )
        if await ledger.has_order(signal_id):
            return {"ok": False, "reason": "duplicate_signal"}
        amount, reason = await self.size_signal(signal)
        if amount <= 0:
            if reason == "no_mark_price":
                return {"ok": False, "reason": "no_mark_price"}
            return {"ok": False, "reason": "risk_rejected", "detail": reason}
        candle = await self._last_closed_candle(signal.symbol, signal.timeframe)
        if candle is None:
            return {"ok": False, "reason": "no_mark_price"}
        market_price = float(candle["close"])
        volume = float(candle.get("volume") or 0.0)
        order = self.paper_engine.submit_sized(signal, amount)
        if order is None:
            return {"ok": False, "reason": "risk_rejected", "detail": reason}
        order.signal_id = signal_id
        position = self.paper_engine.fill_order(
            order.order_id,
            market_price,
            signal.stop_loss,
            signal.exit_price,
            candle_quote_volume=volume * market_price,
            order_book=await self._latest_order_book(signal.symbol),
        )
        if position is None:
            await self._flush_fill_estimates()
            return {"ok": False, "reason": "unfilled"}
        await self._flush_fill_estimates()
        order_id = await ledger.append_order(
            signal_id, signal.symbol, order.side.value, order.filled_quantity
        )
        if order_id is None:
            self.paper_engine.cancel_order(order.order_id)
            return {"ok": False, "reason": "duplicate_signal"}
        ratio = order.filled_quantity / order.quantity if order.quantity > 0 else 0.0
        self._paper_barriers[position.position_id] = (signal.stop_loss, signal.exit_price)
        await ledger.append_position_opened(
            position.position_id,
            signal_id,
            position.symbol,
            signal.timeframe,
            "buy" if order.side.value == "buy" else "sell",
            position.quantity,
            position.entry_price,
            signal.stop_loss,
            signal.exit_price,
            order.fee_paid,
            position.opened_at,
        )
        await self._snapshot_equity({position.symbol: market_price})
        return {
            "ok": True,
            "order_id": order_id,
            "position_id": position.position_id,
            "filled_quantity": order.filled_quantity,
            "fill_ratio": ratio,
            "fill_price": position.entry_price,
            "fee": order.fee_paid,
        }

    async def _last_closed_candle(self, symbol: str, timeframe: str) -> dict[str, Any] | None:
        now = self._utc_now()
        duration = candle_duration(timeframe)
        limit_map = self.config_manager.get("model_data_limits", {})
        lookback = max(int(limit_map.get(timeframe, 500)), 10)
        try:
            frame = await self.market_data_provider.fetch_ohlcv_data(
                symbol, timeframe, limit=lookback
            )
        except Exception as e:
            logger.debug(f"Paper mark price fetch failed for {symbol}-{timeframe}: {e}")
            return None
        if frame is None or frame.empty:
            return None
        for index, row in frame.iloc[::-1].iterrows():
            moment = _utc_moment(index)
            if moment is None or moment + duration > now:
                continue
            return {"timestamp": moment, "close": float(row["close"]), "volume": row.get("volume")}
        return None

    async def _mark_price(self, symbol: str, timeframe: str | None) -> float | None:
        if timeframe is None:
            return None
        candle = await self._last_closed_candle(symbol, timeframe)
        return None if candle is None else float(candle["close"])

    async def rehydrate_paper_positions(self) -> int:
        ledger = self.performance_ledger
        if ledger is None or self._paper_positions_ready:
            return 0
        try:
            rows = await ledger.load_open_positions()
            closed_rows = await ledger.load_closed_positions()
        except Exception as exc:
            self._paper_positions_error = str(exc)
            logger.error(f"Paper portfolio state unavailable: {exc}")
            return 0
        net_closed = sum(
            float(row["pnl"]) - float(row.get("entry_fee", 0.0)) for row in closed_rows
        )
        open_cost = sum(
            float(row["quantity"]) * float(row["entry_price"]) + float(row["fee"]) for row in rows
        )
        open_fees = sum(float(row["fee"]) for row in rows)
        self.portfolio.cash = self.portfolio.initial_cash + net_closed - open_cost
        self.portfolio.realized_pnl = net_closed - open_fees
        for row in rows:
            position = Position(
                position_id=row["position_id"],
                symbol=row["symbol"],
                side=PositionSide.LONG if row["side"] == "buy" else PositionSide.SHORT,
                quantity=row["quantity"],
                entry_price=row["entry_price"],
                stop_loss=row["stop"],
                take_profit=row["target"],
                opened_at=row["opened_at_utc"],
                signal_id=row["signal_id"],
                timeframe=row["timeframe"],
                risk_amount=abs(row["entry_price"] - row["stop"]) * row["quantity"]
                if row["stop"]
                else 0.0,
                fees_paid=row["fee"],
            )
            self.portfolio.positions.setdefault(position.position_id, position)
            self._paper_barriers.setdefault(
                position.position_id, (position.stop_loss, position.take_profit)
            )
        self._paper_positions_error = None
        self._paper_positions_ready = True
        if rows:
            logger.info(f"Rehydrated {len(rows)} open paper position(s).")
        return len(rows)

    async def resolve_open_paper_positions(self, now: datetime) -> int:
        ledger = self.performance_ledger
        if ledger is None:
            return 0
        closed_count = 0
        for position in list(self.portfolio.positions.values()):
            timeframe = position.timeframe
            if timeframe is None:
                continue
            try:
                frame = await self.market_data_provider.fetch_ohlcv_range(
                    position.symbol, timeframe, position.opened_at, now
                )
            except Exception as e:
                logger.debug(f"Paper resolution fetch failed for {position.symbol}: {e}")
                continue
            candles = _frame_candles(frame)
            result = self.paper_engine.resolve_position_with_candles(position.position_id, candles)
            if result is None or result.get("reason") == "no_data":
                continue
            exit_at = result["resolution"].exit_at
            appended = await ledger.append_position_closed(
                position.position_id,
                float(result["exit"]),
                str(result["reason"]),
                exit_at,
                float(result.get("exit_fee", 0.0)),
                float(result.get("funding", 0.0)),
                float(result["pnl"]),
                now,
            )
            if appended:
                closed_count += 1
                await self._snapshot_equity({})
        return closed_count

    async def portfolio_snapshot(self) -> dict[str, Any]:
        prices: dict[str, float] = {}
        for position in self.portfolio.positions.values():
            mark = await self._mark_price(position.symbol, position.timeframe)
            if mark is not None:
                prices[position.symbol] = mark
        snapshot = self.portfolio.snapshot(prices)
        return {
            "equity": snapshot.equity,
            "cash": snapshot.cash,
            "exposure_pct": snapshot.exposure_pct,
            "open_positions": snapshot.open_positions,
            "unrealized_pnl": snapshot.unrealized_pnl,
            "realized_pnl": snapshot.realized_pnl,
        }

    async def cleanup(self):
        logger.info("Cleaning up TradingService resources.")
        if self.learner:
            await self.learner.shutdown()
        if self.model_manager:
            await self.model_manager.shutdown()
