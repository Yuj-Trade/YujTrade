from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.telegram_bot import TelegramBotHandler
from config.settings import ConfigManager
from data.source_health import SourceHealthMonitor
from services.telegram_read_adapters import SourceHealthAdapter

_NOW = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)


def _handler(source_health_port, monitor):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.admin_chat_id = "12345"
    handler._send_message_with_retry = AsyncMock(return_value=True)
    handler._source_health_previous = {}
    handler._source_health_last_alert_at = {}
    handler.source_health_port = source_health_port
    handler.trading_service = SimpleNamespace(
        market_data_provider=SimpleNamespace(source_health=monitor),
        last_errors=0,
        portfolio_snapshot=AsyncMock(
            return_value={"equity": 10000, "exposure_pct": 0.0, "open_positions": 0}
        ),
    )
    handler._is_admin = AsyncMock(return_value=True)
    return handler


def _alert_cfg(enabled: bool = True) -> dict:
    return {
        "source_health_alerts_enabled": enabled,
        "source_health_alert_min_interval_minutes": 30,
    }


async def _health_text(handler) -> str:
    update = SimpleNamespace(message=SimpleNamespace(reply_text=AsyncMock()))
    await handler.health_command(update, None)
    raw = update.message.reply_text.await_args.args[0]
    for ch in (".", "|", "(", ")", "-", "=", "+", "!", "{", "}", "[", "]", "_", "*", "~", ">", "`"):
        raw = raw.replace("\\" + ch, ch)
    return raw


async def test_health_reports_never_probed_as_untested_not_healthy():
    monitor = SourceHealthMonitor()
    for name in ("binance", "coingecko", "coindesk", "messari"):
        monitor.register(name)
    monitor.record_success("binance", 10.0)
    for i in range(5):
        monitor.record_failure("coingecko", f"down {i}")
    handler = _handler(SourceHealthAdapter(monitor), monitor)

    text = await _health_text(handler)
    assert "Sources: 1/4 healthy (2 untested)" in text


async def test_health_all_untested_shows_zero_healthy():
    monitor = SourceHealthMonitor()
    monitor.register("binance")
    monitor.register("coindesk")
    handler = _handler(SourceHealthAdapter(monitor), monitor)

    text = await _health_text(handler)
    assert "Sources: 0/2 healthy (2 untested)" in text


def test_source_health_adapter_maps_untested():
    monitor = SourceHealthMonitor()
    monitor.register("binance")
    monitor.register("coindesk")
    monitor.record_success("binance", 10.0)

    assert SourceHealthAdapter(monitor).snapshot() == {
        "binance": "healthy",
        "coindesk": "untested",
    }


def test_current_source_health_untested_via_adapter_and_raw_dict():
    monitor = SourceHealthMonitor()
    monitor.register("binance")
    monitor.register("coindesk")
    monitor.record_success("binance", 10.0)

    via_adapter = _handler(SourceHealthAdapter(monitor), monitor)
    assert via_adapter._current_source_health() == {"binance": "healthy", "coindesk": "untested"}

    via_dict = _handler(SimpleNamespace(snapshot=monitor.snapshot), monitor)
    assert via_dict._current_source_health() == {"binance": "healthy", "coindesk": "untested"}


async def test_alerts_treat_untested_without_false_recovery_or_transition():
    monitor = SourceHealthMonitor()
    monitor.register("coindesk")
    handler = _handler(SourceHealthAdapter(monitor), monitor)

    await handler.maybe_send_source_health_alerts(_NOW, _alert_cfg())
    handler._send_message_with_retry.assert_not_called()
    assert handler._source_health_previous == {"coindesk": "untested"}

    monitor.record_success("coindesk", 5.0)
    await handler.maybe_send_source_health_alerts(_NOW + timedelta(minutes=5), _alert_cfg())
    handler._send_message_with_retry.assert_not_called()
    assert handler._source_health_previous == {"coindesk": "healthy"}

    for i in range(10):
        monitor.record_failure("coindesk", f"err {i}")
    await handler.maybe_send_source_health_alerts(_NOW + timedelta(minutes=10), _alert_cfg())
    handler._send_message_with_retry.assert_awaited_once_with("12345", "Source coindesk degraded")


async def test_source_health_alerts_default_off_and_disabled_sends_nothing():
    assert ConfigManager.DEFAULT_CONFIG["source_health_alerts_enabled"] is False
    monitor = SourceHealthMonitor()
    monitor.register("binance")
    handler = _handler(SourceHealthAdapter(monitor), monitor)

    await handler.maybe_send_source_health_alerts(_NOW, _alert_cfg(enabled=False))
    handler._send_message_with_retry.assert_not_called()
    assert handler._source_health_previous == {}
