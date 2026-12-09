from types import SimpleNamespace

import pytest

import trading.portfolio_risk_service as risk_module
from domain.portfolio_risk import PortfolioRiskView
from trading.portfolio_risk_service import PortfolioRiskService


def _view():
    return PortfolioRiskView(
        symbols=("BTC/USDT", "ETH/USDT"),
        last_close=(100.0, 150.0),
        returns=((0.01, -0.01), (0.02, -0.02)),
        covariance=((0.0004, 0.0001), (0.0001, 0.0009)),
    )


@pytest.mark.xfail(strict=True, reason="G1: portfolio risk cache keeps a single cycle slot")
async def test_alternating_cycle_keys_build_each_view_once(monkeypatch):
    builds = 0

    async def fake_build(provider, symbols, lookback, min_overlap):
        nonlocal builds
        builds += 1
        return _view()

    monkeypatch.setattr(risk_module, "build_portfolio_risk_view", fake_build)
    service = PortfolioRiskService.__new__(PortfolioRiskService)
    service.symbols = ["BTC/USDT", "ETH/USDT"]
    service.provider = object()
    service.config = SimpleNamespace(
        cluster_corr_threshold=0.7, corr_lookback_days=180, min_overlap_days=60
    )
    service._key = None
    service._view = None
    service._derived = None

    for key in ("A", "B", "A", "B"):
        resolved = await service.resolve(key)
        assert resolved is not None

    assert builds == 2
    assert service.cached("A") is not None
    assert service.cached("B") is not None
