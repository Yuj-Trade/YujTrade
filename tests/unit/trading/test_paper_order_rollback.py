import pytest

from common.core import OrderSide
from domain.costs import legacy_report_profile
from trading.paper_trading import PaperTradingEngine
from trading.portfolio import PortfolioManager


def _engine() -> PaperTradingEngine:
    return PaperTradingEngine(
        portfolio=PortfolioManager(10000.0),
        fee_rate=0.001,
        slippage_rate=0.0,
        cost_profile=legacy_report_profile(0.001, 0.0),
    )


def test_cancel_order_after_a_fill_rolls_back_cash_and_positions():
    engine = _engine()
    order = engine.create_order("BTC/USDT", OrderSide.BUY, 1.0, 100.0, timeframe="1h")
    position = engine.fill_order(order.order_id, 100.0, 90.0, 110.0)
    assert position is not None
    assert engine.portfolio.cash == pytest.approx(9899.9)

    cancelled = engine.cancel_order(order.order_id)

    assert cancelled is True
    assert engine.portfolio.cash == pytest.approx(10000.0)
    assert engine.portfolio.realized_pnl == pytest.approx(0.0)
    assert engine.portfolio.positions == {}
