from unittest.mock import MagicMock

import pytest

from config.settings import ConfigManager
from domain.exchange_types import SHADOW, PlacementResult
from trading.exchanges.execution_service import ExchangeExecutionService
from trading.exchanges.gate_inputs import ExchangeSettings, load_exchange_settings
from trading.live_ledger import LiveLedger


def _settings(**overrides):
    base = dict(
        enabled=("binance",),
        access_profile="general",
        sandbox=False,
        shadow_mode=False,
        live_enabled=False,
        live_review_id="",
        attested_keys=("binance",),
        symbol_allowlist=("BTC/USDT",),
        max_order_notional=50.0,
        max_daily_notional=200.0,
        max_deviation_pct=2.0,
        max_spread_pct=0.5,
        ledger_path="runs/live_ledger.db",
        reconcile_interval_seconds=60.0,
        unknown_after_seconds=120.0,
        request_timeout_ms=15000,
    )
    base.update(overrides)
    return ExchangeSettings(**base)


class FakeGateway:
    def __init__(self):
        self.exchange_id = "binance"
        self.calls = []

    async def load_markets(self):
        self.calls.append("load_markets")

    async def fetch_last(self, symbol):
        self.calls.append("fetch_last")
        return 50_000.0

    async def fetch_top_of_book(self, symbol):
        self.calls.append("fetch_top_of_book")
        return (49_990.0, 50_010.0)

    async def normalize(self, symbol, amount, price):
        self.calls.append("normalize")
        return float(amount), float(price)

    def market_limits(self, symbol):
        return (0.0001, 5.0)

    async def place_limit_order(self, intent):
        self.calls.append("place_limit_order")
        return PlacementResult(accepted=True, exchange_order_id="ex-1")

    async def fetch_free_balance(self, currency):
        self.calls.append("fetch_free_balance")
        return 1.0

    async def close(self):
        self.calls.append("close")


class Factory:
    def __init__(self, gateway):
        self.gateway = gateway
        self.calls = 0

    def __call__(self, spec, sandbox, credentials):
        self.calls += 1
        return self.gateway


@pytest.fixture
async def ledger(tmp_path):
    instance = LiveLedger(tmp_path / "live.db")
    await instance.initialize()
    return instance


@pytest.fixture(autouse=True)
def fake_credentials(monkeypatch):
    from trading.exchanges.credentials import ExchangeCredentials

    credentials = ExchangeCredentials(api_key="fake-key", api_secret="fake-secret")
    monkeypatch.setattr(
        "trading.exchanges.execution_service.credentials_usable",
        lambda spec, sandbox: (True, credentials.as_list()),
    )
    monkeypatch.setattr(
        "trading.exchanges.execution_service.load_exchange_credentials",
        lambda spec, sandbox: credentials,
    )
    return credentials


async def _allow_permissions(spec):
    return True


def _service(gateway, ledger, settings, **kwargs):
    service = ExchangeExecutionService(
        settings=settings,
        ledger=ledger,
        gateway_factory=Factory(gateway),
        permission_check=_allow_permissions,
        review_ok=True,
        **kwargs,
    )
    service.reconciled_venues = {"binance"}
    return service


class _StubConfig:
    def get(self, key, default=None):
        return default


def test_defaults_are_live_off_and_dry_run_on():
    defaults = ConfigManager.DEFAULT_CONFIG
    assert defaults["exchange_live_enabled"] is False
    assert defaults["execution_dry_run"] is True

    settings = load_exchange_settings(_StubConfig())
    assert settings.live_enabled is False

    service = ExchangeExecutionService(
        settings=settings,
        ledger=MagicMock(),
        gateway_factory=Factory(FakeGateway()),
    )
    assert service.execution_dry_run is True


async def test_default_mode_never_calls_place_limit_order(ledger):
    gateway = FakeGateway()
    service = _service(gateway, ledger, _settings())
    factory = service.gateway_factory

    result = await service.submit_signal(
        "binance", "sig-default", "BTC/USDT", "buy", 0.0005, 50_000.0
    )

    assert result.ok is False
    assert result.mode != "live"
    assert result.reason == "execution_dry_run"
    assert "place_limit_order" not in gateway.calls
    assert factory.calls == 0


async def test_shadow_mode_never_calls_place_limit_order(ledger):
    gateway = FakeGateway()
    service = _service(gateway, ledger, _settings(shadow_mode=True))

    result = await service.submit_signal(
        "binance", "sig-shadow", "BTC/USDT", "buy", 0.0005, 50_000.0
    )

    assert result.ok is True
    assert result.mode == "shadow"
    assert result.status == SHADOW
    assert "place_limit_order" not in gateway.calls


async def test_live_mode_without_consumed_confirmation_refuses_before_placement(ledger):
    gateway = FakeGateway()
    service = _service(
        gateway,
        ledger,
        _settings(live_enabled=True),
        execution_dry_run=False,
    )
    factory = service.gateway_factory

    result = await service.submit_signal("binance", "sig-live", "BTC/USDT", "buy", 0.0005, 50_000.0)

    assert result.ok is False
    assert result.mode == "live"
    assert result.reason == "confirmation_missing"
    assert "place_limit_order" not in gateway.calls
    assert factory.calls == 0
