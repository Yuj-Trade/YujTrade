from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pandas as pd
import pytest

import trading.portfolio_risk_service as risk_module
from common.core import SignalType, TradingSignal
from common.exceptions import PortfolioRiskUnavailable
from domain.portfolio_risk import PortfolioRiskView
from services.trading_service import TradingService
from trading.portfolio import PortfolioManager
from trading.portfolio_risk_service import PortfolioRiskService
from trading.risk_manager import RiskManager, build_risk_config


def _signal():
    return TradingSignal(
        symbol="BTC/USDT",
        signal_type=SignalType.BUY,
        entry_price=100.0,
        exit_price=140.0,
        stop_loss=80.0,
        timestamp=datetime.now(UTC),
        timeframe="1d",
        confidence_score=90.0,
        reasons=["test"],
        risk_reward_ratio=2.0,
        predicted_profit=30.0,
        volume_analysis={"volume_ratio": 2.0},
        market_context={"trend_strength": "STRONG"},
        dynamic_levels={},
    )


def _frame():
    start = datetime.now(UTC) - timedelta(days=2)
    return pd.DataFrame(
        [
            {
                "open": 100.0,
                "high": 105.0,
                "low": 95.0,
                "close": 100.0,
                "volume": 1e9,
            }
        ],
        index=[start],
    )


class _EmptyLedger:
    async def load_closed_positions(self):
        return []

    async def load_equity_snapshots(self):
        return []


def _service(mode="enforce"):
    service = TradingService.__new__(TradingService)
    service.portfolio = PortfolioManager(1_000_000.0)
    from config.settings import ConfigManager

    service.risk_manager = RiskManager(build_risk_config(ConfigManager()))
    service.performance_ledger = _EmptyLedger()
    risk = PortfolioRiskService.__new__(PortfolioRiskService)
    risk.symbols = ["BTC/USDT", "ETH/USDT"]
    risk.provider = object()
    risk.config = SimpleNamespace(
        mode=mode,
        corr_lookback_days=180,
        min_overlap_days=60,
        cluster_corr_threshold=0.7,
        max_cluster_exposure_pct=25.0,
        max_daily_portfolio_vol_pct=2.5,
        max_portfolio_cvar95_pct=4.0,
        min_effective_bets=2.0,
        min_portfolio_scale=0.25,
        correlation_penalty_weight=0.5,
        risk_budget_bonus_weight=0.1,
    )
    risk._cache = {}
    service.portfolio_risk = risk
    service.meta_label_service = None
    service.regime_model = None
    service.event_veto = None
    service.config_manager = SimpleNamespace(get=lambda key, default=None: default)
    service.market_data_provider = SimpleNamespace(
        fetch_ohlcv_data=AsyncMock(return_value=_frame())
    )
    return service


def _view():
    return PortfolioRiskView(
        symbols=("BTC/USDT", "ETH/USDT"),
        last_close=(100.0, 150.0),
        returns=tuple(tuple(0.001 * (row + 1) for row in range(10)) for _ in range(2)),
        covariance=((0.0004, 0.0001), (0.0001, 0.0009)),
    )


async def test_enforce_size_signal_builds_view_when_missing(monkeypatch):
    builds = 0

    async def fake_build(provider, symbols, lookback, min_overlap):
        nonlocal builds
        builds += 1
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    service = _service()
    amount, reason = await service.size_signal(_signal())
    assert builds == 1
    assert reason == "ok"
    assert amount > 0


async def test_shadow_size_signal_logs_and_keeps_size(monkeypatch):
    from config.logger import logger

    async def fake_build(provider, symbols, lookback, min_overlap):
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="INFO")
    try:
        shadow_service = _service(mode="shadow")
        shadow_amount, shadow_reason = await shadow_service.size_signal(_signal())
    finally:
        logger.remove(handler_id)
    off_service = _service(mode="off")
    off_amount, off_reason = await off_service.size_signal(_signal())
    assert shadow_reason == "ok"
    assert off_reason == "ok"
    assert shadow_amount == off_amount
    shadow_events = [event for event in events if "portfolio_risk_shadow" in event]
    assert len(shadow_events) == 1


async def test_off_size_signal_never_builds_a_view(monkeypatch):
    builds = 0

    async def fake_build(provider, symbols, lookback, min_overlap):
        nonlocal builds
        builds += 1
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    service = _service(mode="off")
    amount, reason = await service.size_signal(_signal())
    assert builds == 0
    assert reason == "ok"
    assert amount > 0


async def test_portfolio_metrics_count_decision_and_view_build_when_enabled(monkeypatch):
    from common import metrics

    async def fake_build(provider, symbols, lookback, min_overlap):
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    if not metrics._PROM:
        pytest.skip("prometheus_client is not installed")
    decisions = metrics._portfolio_decisions_total.labels("ok")
    builds = metrics._portfolio_view_builds_total.labels("ok")
    decisions_before = decisions._value.get()
    builds_before = builds._value.get()

    monkeypatch.setattr(metrics, "_PORTFOLIO_METRICS_ENABLED", True)
    amount, reason = await _service(mode="enforce").size_signal(_signal())
    assert reason == "ok"
    assert amount > 0
    assert decisions._value.get() == decisions_before + 1
    assert builds._value.get() == builds_before + 1

    monkeypatch.setattr(metrics, "_PORTFOLIO_METRICS_ENABLED", False)
    await _service(mode="enforce").size_signal(_signal())
    assert decisions._value.get() == decisions_before + 1
    assert builds._value.get() == builds_before + 1


class _CapturingLedger:
    def __init__(self):
        self.calls = []

    async def has_resolution(self, signal_id):
        return False

    async def record_resolution(self, record, hmm_state=None, **kwargs):
        self.calls.append((record, hmm_state, kwargs.get("hmm_state_source")))
        return True


def _resolution_service(ledger):
    from datetime import UTC, datetime

    from domain.outcome import Resolution

    service = TradingService.__new__(TradingService)
    service.performance_ledger = ledger
    service.regime_model = SimpleNamespace(mode="hmm", last_state=lambda symbol, timeframe: "bull")
    created = datetime(2026, 1, 1, tzinfo=UTC)
    resolution = Resolution(
        exit_reason="target",
        exit_price=120.0,
        exit_at=datetime(2026, 1, 2, tzinfo=UTC),
        candles_used=3,
        entry_quote_volume=1000.0,
    )
    details = {
        "signal_type": "buy",
        "entry": 100.0,
        "stop": 90.0,
        "target": 120.0,
        "hmm_state": "bear",
    }
    return service, details, created, resolution


async def test_store_resolution_uses_entry_time_hmm_state():
    ledger = _CapturingLedger()
    service, details, created, resolution = _resolution_service(ledger)
    stored = await service._store_resolution(
        "sig-entry", "BTC/USDT", "1h", details, created, resolution
    )
    assert stored is True
    _record, hmm_state, source = ledger.calls[0]
    assert hmm_state == "bear"
    assert source == "entry"


async def test_store_resolution_without_entry_state_records_legacy():
    ledger = _CapturingLedger()
    service, details, created, resolution = _resolution_service(ledger)
    del details["hmm_state"]
    stored = await service._store_resolution(
        "sig-legacy", "BTC/USDT", "1h", details, created, resolution
    )
    assert stored is True
    _record, hmm_state, source = ledger.calls[0]
    assert hmm_state is None
    assert source == "legacy"


class _FakeMeta:
    def __init__(self, mode, probability=None, prime_probability=None):
        self.mode = mode
        self._probability = probability
        self._prime_probability = prime_probability
        self.primed = False
        self.probability_calls = 0

    async def prime(self, signals):
        self.primed = True
        if self._prime_probability is not None:
            self._probability = self._prime_probability

    def probability(self, signal):
        self.probability_calls += 1
        return self._probability


async def test_enforce_meta_without_probability_is_rejected(monkeypatch):
    async def fake_build(provider, symbols, lookback, min_overlap):
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    service = _service(mode="enforce")
    service.meta_label_service = _FakeMeta("enforce", probability=None)
    amount, reason = await service.size_signal(_signal())
    assert amount == 0.0
    assert reason == "meta:unavailable"
    assert service.meta_label_service.primed is True


async def test_enforce_meta_with_priming_uses_probability(monkeypatch):
    async def fake_build(provider, symbols, lookback, min_overlap):
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    service = _service(mode="enforce")
    service.meta_label_service = _FakeMeta("enforce", probability=None, prime_probability=0.9)
    amount, reason = await service.size_signal(_signal())
    assert reason == "ok"
    assert amount > 0
    meta = service.meta_label_service
    assert meta.primed is True
    assert meta.probability_calls >= 1


async def test_shadow_and_off_meta_sizing_matches_baseline(monkeypatch):
    async def fake_build(provider, symbols, lookback, min_overlap):
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    baseline_service = _service(mode="off")
    baseline_amount, baseline_reason = await baseline_service.size_signal(_signal())
    assert baseline_reason == "ok"

    shadow_service = _service(mode="shadow")
    shadow_service.meta_label_service = _FakeMeta("shadow", probability=None)
    shadow_amount, shadow_reason = await shadow_service.size_signal(_signal())
    assert shadow_reason == "ok"
    assert shadow_amount == baseline_amount

    off_service = _service(mode="off")
    off_service.meta_label_service = _FakeMeta("off", probability=None)
    off_amount, off_reason = await off_service.size_signal(_signal())
    assert off_reason == "ok"
    assert off_amount == baseline_amount


async def test_shadow_selection_sizes_every_candidate_without_changing_output(monkeypatch):
    from config.logger import logger

    async def fake_build(provider, symbols, lookback, min_overlap):
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    signals = [_signal(), _signal()]
    signals[1] = TradingSignal(
        symbol="ETH/USDT",
        signal_type=SignalType.BUY,
        entry_price=100.0,
        exit_price=140.0,
        stop_loss=80.0,
        timestamp=datetime.now(UTC),
        timeframe="1d",
        confidence_score=80.0,
        reasons=["test"],
        risk_reward_ratio=2.0,
        predicted_profit=40.0,
        volume_analysis={"volume_ratio": 2.0},
        market_context={"trend_strength": "STRONG"},
        dynamic_levels={},
    )

    def prepare(service):
        service.config_manager = SimpleNamespace(
            get=lambda key, default=None: 5 if key == "max_signals_per_timeframe" else default
        )
        service._cycle_log = logger
        service._run_id = "cycle-shadow-selection"
        service.meta_label_service = SimpleNamespace(mode="off")
        service.event_veto = None
        return service

    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="INFO")
    try:
        shadow_result = await prepare(_service(mode="shadow"))._select_candidates(list(signals))
    finally:
        logger.remove(handler_id)
    off_result = await prepare(_service(mode="off"))._select_candidates(list(signals))

    assert [signal.symbol for signal in shadow_result] == [signal.symbol for signal in off_result]
    sizing_events = [
        event for event in events if "portfolio_risk_shadow:" in event and "k=" in event
    ]
    assert len(sizing_events) == len(shadow_result) == 2


def _outside_signal():
    return TradingSignal(
        symbol="ETH/USDT",
        signal_type=SignalType.BUY,
        entry_price=100.0,
        exit_price=140.0,
        stop_loss=80.0,
        timestamp=datetime.now(UTC),
        timeframe="1d",
        confidence_score=90.0,
        reasons=["test"],
        risk_reward_ratio=2.0,
        predicted_profit=30.0,
        volume_analysis={"volume_ratio": 2.0},
        market_context={"trend_strength": "STRONG"},
        dynamic_levels={},
    )


def _btc_only_view():
    return PortfolioRiskView(
        symbols=("BTC/USDT",),
        last_close=(100.0,),
        returns=(tuple(0.001 * (row + 1) for row in range(10)),),
        covariance=((0.0004,),),
    )


async def test_enforce_outside_universe_symbol_reports_explicit_reason(monkeypatch):
    async def fake_build(provider, symbols, lookback, min_overlap):
        return _btc_only_view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    service = _service(mode="enforce")
    amount, reason = await service.size_signal(_outside_signal())
    assert amount == 0.0
    assert reason == "portfolio:symbol_outside_universe"


async def test_shadow_outside_universe_symbol_warns_without_changing_size(monkeypatch):
    from config.logger import logger

    async def fake_build(provider, symbols, lookback, min_overlap):
        return _btc_only_view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        shadow_amount, shadow_reason = await _service(mode="shadow").size_signal(_outside_signal())
    finally:
        logger.remove(handler_id)
    off_amount, off_reason = await _service(mode="off").size_signal(_outside_signal())
    assert shadow_reason == "ok"
    assert off_reason == "ok"
    assert shadow_amount == off_amount
    assert shadow_amount > 0
    assert any("symbol_outside_universe" in event for event in events)


async def test_off_mode_outside_universe_symbol_has_no_new_log(monkeypatch):
    from config.logger import logger

    builds = 0

    async def fake_build(provider, symbols, lookback, min_overlap):
        nonlocal builds
        builds += 1
        return _btc_only_view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        amount, reason = await _service(mode="off").size_signal(_outside_signal())
    finally:
        logger.remove(handler_id)
    assert builds == 0
    assert reason == "ok"
    assert amount > 0
    assert not any("symbol_outside_universe" in event for event in events)


async def test_enforce_size_signal_reports_unavailable_view(monkeypatch):
    async def failing_build(provider, symbols, lookback, min_overlap):
        raise PortfolioRiskUnavailable("no view")

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", failing_build)
    service = _service()
    amount, reason = await service.size_signal(_signal())
    assert amount == 0.0
    assert reason == "portfolio:corr_unavailable"
