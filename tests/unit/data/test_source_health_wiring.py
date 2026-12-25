from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.telegram_bot import TelegramBotHandler
from common.exceptions import InsufficientDataError, NetworkError
from data.data_provider import MarketDataProvider
from data.source_health import SourceHealthMonitor
from services.telegram_read_adapters import SourceHealthAdapter

_START = datetime(2024, 1, 1, tzinfo=UTC)


def _make_provider() -> MarketDataProvider:
    rm, cm = MagicMock(), MagicMock()
    cm.get.side_effect = lambda key, default=None: default
    provider = MarketDataProvider(rm, cm)
    provider.session = MagicMock()
    provider.session.closed = False
    provider.redis = None
    provider.ohlcv_store = None
    return provider


def _range_rows(first: datetime, count: int) -> list[list[object]]:
    return [
        [
            int((first + timedelta(hours=i)).timestamp() * 1000),
            "100",
            "101",
            "99",
            "100.5",
            "10",
            0,
            "0",
            0,
            "0",
            "0",
            "0",
        ]
        for i in range(count)
    ]


def _handler(provider, config: dict | None = None):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.admin_chat_id = "12345"
    handler._send_message_with_retry = AsyncMock(return_value=True)
    handler.source_health_port = SourceHealthAdapter(provider.source_health)
    handler.trading_service = SimpleNamespace(
        market_data_provider=provider,
        last_errors=0,
        portfolio_snapshot=AsyncMock(
            return_value={"equity": 10000, "exposure_pct": 0.0, "open_positions": 0}
        ),
    )
    return handler


def _notification_config(**overrides):
    values = {
        "source_health_alerts_enabled": True,
        "source_health_alert_min_interval_minutes": 30,
    }
    values.update(overrides)
    return SimpleNamespace(config=values)


def test_provider_creates_source_health_monitor_in_init():
    provider = _make_provider()
    assert isinstance(provider.source_health, SourceHealthMonitor)


def test_rebuild_keyed_fetchers_registers_source_names():
    provider = _make_provider()
    provider.binance_fetcher = SimpleNamespace(source_name="binance")
    provider.coindesk_fetcher = None
    provider.coingecko_fetcher = None
    provider.alphavantage_fetcher = None
    provider.messari_fetcher = None
    provider.news_fetcher = None
    provider.market_indices_fetcher = None

    def fake_build(common_args):
        provider.coindesk_fetcher = SimpleNamespace(source_name="coindesk")

    provider._build_keyed_fetchers = fake_build
    provider.rebuild_keyed_fetchers()
    assert set(provider.source_health.snapshot()) >= {"binance", "coindesk"}


async def test_ohlcv_sources_record_real_outcomes(valid_1h_ohlcv):
    provider = _make_provider()
    provider.binance_fetcher = AsyncMock()
    provider.binance_fetcher.get_historical_ohlc = AsyncMock(return_value=valid_1h_ohlcv)
    provider.coindesk_fetcher = MagicMock()
    provider.coindesk_fetcher.supports_ohlcv.return_value = True
    provider.coindesk_fetcher.get_historical_ohlc = AsyncMock(
        side_effect=NetworkError("coindesk down")
    )

    result = await provider.fetch_ohlcv_data("BTC/USDT", "1h", limit=600, bypass_cache=True)
    assert result is not None
    snap = provider.source_health.snapshot()
    assert snap["binance"]["success"] == 1
    assert snap["binance"]["fail"] == 0
    assert snap["binance"]["ok"] is True
    assert snap["coindesk"]["fail"] == 1
    assert "coindesk down" in snap["coindesk"]["last_error"]


async def test_ohlcv_all_sources_failing_records_failures():
    provider = _make_provider()
    provider.binance_fetcher = AsyncMock()
    provider.binance_fetcher.get_historical_ohlc = AsyncMock(
        side_effect=NetworkError("binance down")
    )
    provider.coindesk_fetcher = MagicMock()
    provider.coindesk_fetcher.supports_ohlcv.return_value = True
    provider.coindesk_fetcher.get_historical_ohlc = AsyncMock(return_value=None)

    with pytest.raises(InsufficientDataError):
        await provider._fetch_ohlcv_from_sources("BTC/USDT", "1h", 600)
    snap = provider.source_health.snapshot()
    assert snap["binance"]["fail"] == 1
    assert "binance down" in snap["binance"]["last_error"]
    assert snap["coindesk"]["fail"] == 1


async def test_enrichment_and_range_outcomes_recorded():
    provider = _make_provider()
    provider.binance_fetcher = AsyncMock()
    provider.binance_fetcher.get_order_book_depth = AsyncMock(side_effect=RuntimeError("ob down"))
    assert await provider.get_order_book("BTC/USDT") is None
    assert provider.source_health.snapshot()["binance"]["fail"] == 1

    sentinel = MagicMock(name="OrderBook")
    provider.binance_fetcher.get_order_book_depth = AsyncMock(return_value=sentinel)
    assert await provider.get_order_book("BTC/USDT") is sentinel
    assert provider.source_health.snapshot()["binance"]["success"] == 1

    provider.news_fetcher = AsyncMock()
    provider.news_fetcher.source_name = "news_aggregator"
    provider.news_fetcher.fetch_sentiment_analysis = AsyncMock(
        side_effect=RuntimeError("news down")
    )
    assert await provider.get_news_sentiment(["BTC"]) is None
    assert provider.source_health.snapshot()["news_aggregator"]["fail"] == 1

    provider.news_fetcher.fetch_sentiment_analysis = AsyncMock(return_value={"score": 1})
    assert await provider.get_news_sentiment(["BTC"]) == {"score": 1}
    assert provider.source_health.snapshot()["news_aggregator"]["success"] == 1

    fetcher = SimpleNamespace(get_kline_data=AsyncMock(return_value=_range_rows(_START, 5)))
    provider.binance_fetcher = fetcher
    frame = await provider.fetch_ohlcv_range("BTC/USDT", "1h", _START, _START + timedelta(hours=5))
    assert len(frame) == 5
    snap = provider.source_health.snapshot()
    assert snap["binance"]["success"] == 2


async def test_health_command_and_alerts_use_wired_monitor():
    provider = _make_provider()
    provider.source_health.record_success("binance", 10.0)
    handler = _handler(provider)
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    context = MagicMock()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.health_command(update, context)
    text = update.message.reply_text.await_args.args[0]
    assert "Sources: 1/1 healthy" in text

    now = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
    await handler.maybe_send_source_health_alerts(now, _notification_config())
    handler._send_message_with_retry.assert_not_called()

    for i in range(10):
        provider.source_health.record_failure("binance", f"err {i}")

    update.message.reply_text.reset_mock()
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.health_command(update, context)
    text = update.message.reply_text.await_args.args[0]
    assert "Sources: 0/1 healthy" in text

    await handler.maybe_send_source_health_alerts(
        now + timedelta(minutes=1), _notification_config()
    )
    handler._send_message_with_retry.assert_awaited_once_with("12345", "Source binance degraded")

    handler._send_message_with_retry.reset_mock()
    await handler.maybe_send_source_health_alerts(
        now + timedelta(minutes=2), _notification_config(source_health_alerts_enabled=False)
    )
    handler._send_message_with_retry.assert_not_called()
