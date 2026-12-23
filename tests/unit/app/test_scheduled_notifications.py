import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.telegram_bot import TelegramBotHandler

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


class _GetConfig:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


def _handler(health, sender_results=None):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.admin_chat_id = "12345"
    if sender_results is None:
        handler._send_message_with_retry = AsyncMock(return_value=True)
    else:
        handler._send_message_with_retry = AsyncMock(side_effect=list(sender_results))
    handler.source_health_port = SimpleNamespace(snapshot=lambda: dict(health))
    handler.trading_service = SimpleNamespace()
    return handler


def _config(**overrides):
    values = {
        "source_health_alerts_enabled": True,
        "source_health_alert_min_interval_minutes": 30,
    }
    values.update(overrides)
    return SimpleNamespace(config=values)


async def test_source_health_disabled_sends_nothing():
    health = {"a": "healthy"}
    handler = _handler(health)
    config = _config(source_health_alerts_enabled=False)

    await handler.maybe_send_source_health_alerts(NOW, config)
    health["a"] = "degraded"
    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=1), config)

    handler._send_message_with_retry.assert_not_called()


async def test_source_health_enabled_sends_once_per_transition():
    health = {"a": "healthy"}
    handler = _handler(health)
    config = _config()

    await handler.maybe_send_source_health_alerts(NOW, config)
    handler._send_message_with_retry.assert_not_called()

    health["a"] = "degraded"
    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=1), config)
    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=2), config)

    handler._send_message_with_retry.assert_awaited_once_with("12345", "Source a degraded")

    health["a"] = "healthy"
    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=3), config)
    assert handler._send_message_with_retry.await_count == 2
    assert handler._send_message_with_retry.await_args_list[1].args == (
        "12345",
        "Source a recovered",
    )


async def test_source_health_send_failure_is_retried_next_tick():
    health = {"a": "healthy"}
    handler = _handler(health, sender_results=[False, True])
    config = _config()

    await handler.maybe_send_source_health_alerts(NOW, config)
    health["a"] = "degraded"
    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=1), config)
    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=2), config)
    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=3), config)

    assert handler._send_message_with_retry.await_count == 2


async def test_source_health_minimum_interval_suppresses_then_sends():
    health = {"a": "healthy"}
    handler = _handler(health)
    config = _config()
    degraded_at = NOW + timedelta(hours=1)

    await handler.maybe_send_source_health_alerts(NOW, config)
    health["a"] = "degraded"
    await handler.maybe_send_source_health_alerts(degraded_at, config)
    assert handler._send_message_with_retry.await_count == 1

    health["a"] = "healthy"
    await handler.maybe_send_source_health_alerts(degraded_at + timedelta(minutes=10), config)
    assert handler._send_message_with_retry.await_count == 1

    await handler.maybe_send_source_health_alerts(degraded_at + timedelta(minutes=35), config)
    assert handler._send_message_with_retry.await_count == 2


async def test_source_health_quiet_hours_block_without_losing_transition():
    health = {"a": "healthy"}
    handler = _handler(health)
    config = _config(
        quiet_hours_enabled=True,
        quiet_hours_start=12,
        quiet_hours_end=13,
        quiet_hours_timezone="UTC",
    )

    await handler.maybe_send_source_health_alerts(NOW - timedelta(hours=2), config)
    health["a"] = "degraded"
    await handler.maybe_send_source_health_alerts(NOW + timedelta(minutes=30), config)
    handler._send_message_with_retry.assert_not_called()

    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=2), config)
    handler._send_message_with_retry.assert_awaited_once_with("12345", "Source a degraded")


async def test_source_health_honours_get_only_profile_config():
    health = {"a": "healthy"}
    handler = _handler(health)
    config = _GetConfig(
        {
            "source_health_alerts_enabled": True,
            "source_health_alert_min_interval_minutes": 30,
        }
    )

    await handler.maybe_send_source_health_alerts(NOW, config)
    health["a"] = "degraded"
    await handler.maybe_send_source_health_alerts(NOW + timedelta(hours=1), config)

    handler._send_message_with_retry.assert_awaited_once_with("12345", "Source a degraded")


async def test_scheduled_loop_calls_source_health_tick():
    import main as main_module

    app = main_module.MainApp.__new__(main_module.MainApp)
    app.shutdown_event = asyncio.Event()

    async def _run_analysis():
        app.shutdown_event.set()

    app.scheduler_store = SimpleNamespace(
        is_due=AsyncMock(return_value=True),
        record=AsyncMock(),
    )
    app.bot_handler = SimpleNamespace(
        run_scheduled_analysis=AsyncMock(side_effect=_run_analysis),
        maybe_send_daily_digest=AsyncMock(),
        maybe_send_source_health_alerts=AsyncMock(),
    )
    config_manager = SimpleNamespace(
        get=lambda key, default=None: "*/1" if key == "schedule_hour" else default
    )

    await app._scheduled_analysis_loop(config_manager)

    app.bot_handler.maybe_send_source_health_alerts.assert_awaited_once()
    app.bot_handler.maybe_send_daily_digest.assert_awaited_once()
