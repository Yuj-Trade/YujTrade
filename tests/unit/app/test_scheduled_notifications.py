import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.telegram_bot import TelegramBotHandler
from application.performance_report import PerformanceConfig, build_performance_report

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
        maybe_send_weekly_report=AsyncMock(),
    )
    config_manager = SimpleNamespace(
        get=lambda key, default=None: "*/1" if key == "schedule_hour" else default
    )

    await app._scheduled_analysis_loop(config_manager)

    app.bot_handler.maybe_send_source_health_alerts.assert_awaited_once()
    app.bot_handler.maybe_send_weekly_report.assert_awaited_once()
    app.bot_handler.maybe_send_daily_digest.assert_awaited_once()


def _weekly_report():
    config = PerformanceConfig(
        initial_cash=10000.0,
        risk_per_trade_pct=1.0,
        fee_rate=0.0,
        slippage_rate=0.0,
        rf_annual=0.0,
        periods_per_year=365.0,
        min_trades_for_ratios=3,
    )
    return build_performance_report([], config, NOW)


def _weekly_handler(sender_results=None):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.admin_chat_id = "12345"
    if sender_results is None:
        handler._send_message_with_retry = AsyncMock(return_value=True)
    else:
        handler._send_message_with_retry = AsyncMock(side_effect=list(sender_results))
    handler.trading_service = SimpleNamespace(
        build_performance_report=AsyncMock(return_value=_weekly_report())
    )
    handler.source_health_port = SimpleNamespace(snapshot=lambda: {})
    return handler


def _weekly_config(tmp_path, **overrides):
    values = {
        "weekly_report_enabled": True,
        "weekly_report_state_path": str(tmp_path / "weekly_sent.json"),
    }
    values.update(overrides)
    return SimpleNamespace(config=values)


async def test_weekly_report_disabled_sends_nothing_and_writes_nothing(tmp_path):
    handler = _weekly_handler()
    config = _weekly_config(tmp_path, weekly_report_enabled=False)

    await handler.maybe_send_weekly_report(NOW, config)

    handler._send_message_with_retry.assert_not_called()
    handler.trading_service.build_performance_report.assert_not_called()
    assert not (tmp_path / "weekly_sent.json").exists()


async def test_weekly_report_sends_once_per_iso_week_across_instances(tmp_path):
    config = _weekly_config(tmp_path)
    first = _weekly_handler()
    await first.maybe_send_weekly_report(NOW, config)
    await first.maybe_send_weekly_report(NOW + timedelta(days=1), config)
    first._send_message_with_retry.assert_awaited_once()
    sent_text = first._send_message_with_retry.await_args_list[0].args[1]
    assert sent_text.startswith("Weekly report:")

    restarted = _weekly_handler()
    await restarted.maybe_send_weekly_report(NOW + timedelta(days=2), config)
    restarted._send_message_with_retry.assert_not_called()

    await restarted.maybe_send_weekly_report(NOW + timedelta(days=7), config)
    restarted._send_message_with_retry.assert_awaited_once()


async def test_weekly_report_failure_is_retried_and_week_marked_only_after_send(tmp_path):
    handler = _weekly_handler(sender_results=[False, True])
    config = _weekly_config(tmp_path)
    state_path = tmp_path / "weekly_sent.json"

    await handler.maybe_send_weekly_report(NOW, config)
    assert not state_path.exists()

    await handler.maybe_send_weekly_report(NOW + timedelta(hours=1), config)
    assert state_path.exists()

    await handler.maybe_send_weekly_report(NOW + timedelta(hours=2), config)
    assert handler._send_message_with_retry.await_count == 2


async def test_weekly_report_quiet_hours_block_without_marking_week(tmp_path):
    handler = _weekly_handler()
    config = _weekly_config(
        tmp_path,
        quiet_hours_enabled=True,
        quiet_hours_start=12,
        quiet_hours_end=13,
        quiet_hours_timezone="UTC",
    )

    await handler.maybe_send_weekly_report(NOW, config)
    handler._send_message_with_retry.assert_not_called()
    assert not (tmp_path / "weekly_sent.json").exists()

    await handler.maybe_send_weekly_report(NOW + timedelta(hours=2), config)
    handler._send_message_with_retry.assert_awaited_once()


async def test_weekly_report_honours_get_only_profile_config(tmp_path):
    handler = _weekly_handler()
    config = _GetConfig(
        {
            "weekly_report_enabled": True,
            "weekly_report_state_path": str(tmp_path / "weekly_sent.json"),
        }
    )

    await handler.maybe_send_weekly_report(NOW, config)

    handler._send_message_with_retry.assert_awaited_once()
    assert (tmp_path / "weekly_sent.json").exists()
