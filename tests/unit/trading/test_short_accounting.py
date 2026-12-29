import pytest

from common.core import OrderSide
from domain.costs import legacy_report_profile
from trading.paper_trading import PaperTradingEngine
from trading.portfolio import PortfolioManager

SYMBOL = "BTC/USDT"
ENTRY = 50000.0
QUANTITY = 0.02


def _engine() -> PaperTradingEngine:
    return PaperTradingEngine(
        portfolio=PortfolioManager(10000.0),
        fee_rate=0.001,
        slippage_rate=0.0,
        cost_profile=legacy_report_profile(0.001, 0.0),
    )


def _fill(engine: PaperTradingEngine, side: OrderSide):
    order = engine.create_order(SYMBOL, side, QUANTITY, ENTRY, timeframe="1h")
    position = engine.fill_order(order.order_id, ENTRY, ENTRY * 0.9, ENTRY * 1.1)
    assert position is not None
    assert order.fee_paid == pytest.approx(1.0)
    return position


def test_long_open_reserves_cost_and_reports_equity():
    engine = _engine()

    _fill(engine, OrderSide.BUY)

    assert engine.portfolio.cash == pytest.approx(8999.0)
    assert engine.portfolio.equity({SYMBOL: ENTRY}) == pytest.approx(9999.0)


def test_short_open_reserves_collateral_and_reports_equity():
    engine = _engine()

    _fill(engine, OrderSide.SELL)

    assert engine.portfolio.cash == pytest.approx(8999.0)
    assert engine.portfolio.equity({SYMBOL: ENTRY}) == pytest.approx(9999.0)
    assert engine.portfolio.equity({SYMBOL: 45000.0}) == pytest.approx(10099.0)


def test_short_flat_close_returns_collateral_less_entry_fee():
    engine = _engine()
    position = _fill(engine, OrderSide.SELL)

    engine.portfolio.close_position(position.position_id, ENTRY, fee=0.0)

    assert engine.portfolio.cash == pytest.approx(9999.0)


@pytest.mark.parametrize(
    "exit_price, expected_cash",
    [(45000.0, 10099.0), (55000.0, 9899.0)],
)
def test_short_close_realizes_directional_pnl(exit_price, expected_cash):
    engine = _engine()
    position = _fill(engine, OrderSide.SELL)

    engine.portfolio.close_position(position.position_id, exit_price, fee=0.0)

    assert engine.portfolio.cash == pytest.approx(expected_cash)
