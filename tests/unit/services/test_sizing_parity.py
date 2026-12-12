from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pandas as pd
import pytest

from common.core import Position, PositionSide, SignalType, TradingSignal
from config.settings import ConfigManager
from services.trading_service import TradingService, size_signal_for
from trading.ledger import PaperLedger
from trading.paper_trading import PaperTradingEngine
from trading.portfolio import PortfolioManager
from trading.risk_manager import RiskManager, build_risk_config


def _signal(symbol="BTC/USDT", entry=100.0, stop=80.0, target=140.0, volatility=None):
    context = {"trend_strength": "STRONG"}
    if volatility is not None:
        context["volatility"] = volatility
    return TradingSignal(
        symbol=symbol,
        signal_type=SignalType.BUY,
        entry_price=entry,
        exit_price=target,
        stop_loss=stop,
        timestamp=datetime.now(UTC),
        timeframe="1d",
        confidence_score=90.0,
        reasons=["test"],
        risk_reward_ratio=2.0,
        predicted_profit=40.0,
        volume_analysis={"volume_ratio": 2.0},
        market_context=context,
        dynamic_levels={},
    )


def _risk_manager():
    return RiskManager(build_risk_config(ConfigManager()))


def _frame(close=100.0):
    start = datetime.now(UTC) - timedelta(days=2)
    return pd.DataFrame(
        [
            {
                "open": close,
                "high": close * 1.05,
                "low": close * 0.95,
                "close": close,
                "volume": 1e9,
            }
        ],
        index=[start],
    )


def _service(tmp_path, name):
    service = TradingService.__new__(TradingService)
    config = ConfigManager(
        config_path=str(tmp_path / f"{name}-config.json"),
        weights_path=str(tmp_path / f"{name}-weights.json"),
    )
    service.config_manager = config
    service.market_data_provider = SimpleNamespace(
        fetch_ohlcv_data=AsyncMock(return_value=_frame()),
        fetch_ohlcv_range=AsyncMock(return_value=_frame()),
    )
    service.portfolio = PortfolioManager(1_000_000.0)
    service.risk_manager = _risk_manager()
    service.paper_engine = PaperTradingEngine(
        portfolio=service.portfolio,
        risk_manager=service.risk_manager,
        fee_rate=0.001,
        slippage_rate=0.0005,
    )
    service.performance_ledger = PaperLedger(tmp_path / f"{name}-ledger.db")
    service.portfolio_risk = None
    service.meta_label_service = None
    service.regime_model = None
    service.event_veto = None
    service.orderbook_recorder = None
    service._paper_barriers = {}
    service._paper_positions_ready = False
    return service


async def test_paper_and_exchange_sizes_match_at_every_volatility(tmp_path):
    for volatility in (0.5, 1.0, 2.0, 3.0, 4.0):
        signal = _signal(volatility=volatility)
        exchange_service = _service(tmp_path, f"exchange-{volatility}")
        exchange_amount, exchange_reason = await exchange_service.size_signal(signal)
        paper_service = _service(tmp_path, f"paper-{volatility}")
        result = await paper_service.execute_signal(signal)
        assert exchange_reason == "ok", volatility
        assert result["ok"] is True, volatility
        assert result["filled_quantity"] == pytest.approx(exchange_amount), volatility


class _FakeMeta:
    def __init__(self, mode, probability):
        self.mode = mode
        self._probability = probability

    def probability(self, signal):
        return self._probability


def test_size_signal_for_enforce_meta_missing_probability():
    portfolio = PortfolioManager(100_000.0)
    manager = _risk_manager()
    signal = _signal()
    amount, reason = size_signal_for(
        signal,
        portfolio,
        manager,
        {"BTC/USDT": 100.0},
        meta_label=_FakeMeta("enforce", None),
    )
    assert (amount, reason) == (0.0, "meta:unavailable")
    priced, priced_reason = size_signal_for(
        signal,
        portfolio,
        manager,
        {"BTC/USDT": 100.0},
        meta_label=_FakeMeta("enforce", 0.9),
    )
    assert priced_reason == "ok"
    expected = manager.evaluate(
        signal, 100_000.0, 0.0, 0, current_vol_pct=0.0, win_rate=0.9, payoff=2.0
    )
    assert priced == pytest.approx(float(expected.position_size))


def test_sizing_values_open_positions_at_mark():
    portfolio = PortfolioManager(1_000.0)
    portfolio.positions["eth-1"] = Position(
        position_id="eth-1",
        symbol="ETH/USDT",
        side=PositionSide.LONG,
        quantity=1.0,
        entry_price=100.0,
        stop_loss=90.0,
        take_profit=150.0,
        opened_at=datetime.now(UTC),
        timeframe="1d",
    )
    manager = _risk_manager()
    signal = _signal()
    marked_prices = {"BTC/USDT": 100.0, "ETH/USDT": 150.0}
    amount, reason = size_signal_for(signal, portfolio, manager, marked_prices)
    assert portfolio.equity(marked_prices) == pytest.approx(1150.0)
    exposure = portfolio.exposure_pct(marked_prices)
    expected = manager.evaluate(
        signal, 1150.0, exposure, 1, current_vol_pct=0.0, win_rate=0.5, payoff=2.0
    )
    assert reason == "ok"
    assert amount == pytest.approx(float(expected.position_size))
