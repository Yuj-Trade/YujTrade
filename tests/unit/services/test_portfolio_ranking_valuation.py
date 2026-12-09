from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pandas as pd
import pytest

import trading.portfolio_risk_service as risk_module
from common.core import Position, PositionSide, SignalType, TradingSignal
from domain.portfolio_risk import PortfolioRiskView
from services.trading_service import TradingService
from trading.portfolio import PortfolioManager
from trading.portfolio_risk_service import PortfolioRiskService


def _signal(symbol="BTC/USDT"):
    return TradingSignal(
        symbol=symbol,
        signal_type=SignalType.BUY,
        entry_price=100.0,
        exit_price=140.0,
        stop_loss=80.0,
        timestamp=datetime.now(UTC),
        timeframe="1d",
        confidence_score=90.0,
        reasons=["test"],
        risk_reward_ratio=2.0,
        predicted_profit=40.0,
        volume_analysis={"volume_ratio": 2.0},
        market_context={"trend_strength": "STRONG"},
        dynamic_levels={},
    )


def _frame(close):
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


def _service(monkeypatch, mark_close=150.0):
    async def fake_build(provider, symbols, lookback, min_overlap):
        return PortfolioRiskView(
            symbols=("BTC/USDT",),
            last_close=(100.0,),
            returns=((0.01, -0.01),),
            covariance=((0.0004,),),
        )

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    service = TradingService.__new__(TradingService)
    service._run_id = "cycle-valuation"
    service.portfolio = PortfolioManager(1_000.0)
    service.portfolio.positions["eth-1"] = Position(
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
    risk_service = PortfolioRiskService.__new__(PortfolioRiskService)
    risk_service.symbols = ["BTC/USDT"]
    risk_service.provider = object()
    risk_service.config = SimpleNamespace(
        mode="enforce",
        corr_lookback_days=180,
        min_overlap_days=60,
        cluster_corr_threshold=0.7,
        correlation_penalty_weight=0.5,
        risk_budget_bonus_weight=0.1,
    )
    risk_service._key = None
    risk_service._view = None
    risk_service._derived = None
    service.portfolio_risk = risk_service
    service.config_manager = SimpleNamespace(get=lambda key, default=None: default)
    frame = _frame(mark_close) if mark_close is not None else pd.DataFrame()
    service.market_data_provider = SimpleNamespace(fetch_ohlcv_data=AsyncMock(return_value=frame))
    return service


async def test_ranking_equity_values_out_of_view_positions_at_mark(monkeypatch):
    service = _service(monkeypatch)
    captured = {}

    def capture_book_weights(portfolio, view, equity, prices=None):
        captured["equity"] = equity
        captured["prices"] = prices
        return {}

    service.portfolio_risk.book_weights = capture_book_weights
    ranked = [_signal()]
    result = await service._apply_portfolio_ranking(ranked)
    assert result == ranked
    assert captured["equity"] == pytest.approx(1150.0)
    assert captured["prices"] == {"BTC/USDT": 100.0, "ETH/USDT": 150.0}


async def test_ranking_keeps_order_when_a_mark_is_missing(monkeypatch):
    service = _service(monkeypatch, mark_close=None)
    ranked = [_signal()]
    result = await service._apply_portfolio_ranking(ranked)
    assert result == ranked
