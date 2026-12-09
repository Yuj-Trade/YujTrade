from datetime import UTC, datetime

import pytest

from common.core import Position, PositionSide, SignalType, TradingSignal
from services.trading_service import size_signal_for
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
        risk_reward_ratio=3.0,
        predicted_profit=30.0,
        volume_analysis={"volume_ratio": 2.0},
        market_context=context,
        dynamic_levels={},
    )


def _risk_manager():
    from config.settings import ConfigManager

    return RiskManager(build_risk_config(ConfigManager()))


def _paper_amount(signal, portfolio, manager):
    engine = PaperTradingEngine(
        portfolio=portfolio,
        risk_manager=manager,
        fee_rate=0.001,
        slippage_rate=0.0005,
    )
    prices = {signal.symbol: float(signal.entry_price)}
    equity = portfolio.equity(prices)
    volatility = float((signal.market_context or {}).get("volatility") or 0.0)
    order = engine.submit_signal(signal, equity, prices, volatility)
    return 0.0 if order is None else float(order.quantity)


def _exchange_amount(signal, portfolio, manager):
    amount, _reason = size_signal_for(signal, portfolio, manager)
    return amount


@pytest.mark.xfail(strict=True, reason="G1: paper and exchange sizing diverge on volatility")
def test_paper_and_exchange_sizes_match_at_every_volatility():
    for volatility in (0.5, 1.0, 2.0, 3.0, 4.0):
        portfolio = PortfolioManager(1_000_000.0)
        manager = _risk_manager()
        signal = _signal(volatility=volatility)
        paper = _paper_amount(signal, portfolio, manager)
        exchange = _exchange_amount(signal, portfolio, manager)
        assert paper == pytest.approx(exchange), volatility


@pytest.mark.xfail(strict=True, reason="G1: open positions are valued at entry, not at mark")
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
    amount, reason = size_signal_for(signal, portfolio, manager)
    marked_prices = {"BTC/USDT": 100.0, "ETH/USDT": 150.0}
    assert portfolio.equity(marked_prices) == pytest.approx(1150.0)
    exposure = portfolio.exposure_pct(marked_prices)
    expected = manager.evaluate(
        signal, 1150.0, exposure, 1, current_vol_pct=0.0, win_rate=0.5, payoff=2.0
    )
    assert reason == "ok"
    assert amount == pytest.approx(float(expected.position_size))
