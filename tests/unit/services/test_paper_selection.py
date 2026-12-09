from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.telegram_bot import TelegramBotHandler
from common.core import SignalType, TradingSignal


def _signal(symbol, confidence):
    return TradingSignal(
        symbol=symbol,
        signal_type=SignalType.BUY,
        entry_price=100.0,
        exit_price=130.0,
        stop_loss=90.0,
        timestamp=datetime.now(UTC),
        timeframe="1h",
        confidence_score=confidence,
        reasons=["test"],
        risk_reward_ratio=3.0,
        predicted_profit=30.0,
        volume_analysis={"volume_ratio": 2.0},
        market_context={"trend_strength": "STRONG"},
        dynamic_levels={},
    )


def _handler(signals):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    service = SimpleNamespace(
        run_quick_analysis=AsyncMock(return_value=list(signals)),
        execute_signal=AsyncMock(return_value={"ok": True}),
    )
    handler.trading_service = service
    handler.config_manager = MagicMock()
    return handler, service


def _update():
    update = MagicMock(name="Update")
    update.message.reply_text = AsyncMock()
    context = MagicMock(name="Context")
    context.args = ["1h"]
    return update, context


def _executed_symbols(service):
    return [call.args[0].symbol for call in service.execute_signal.await_args_list]


@pytest.mark.xfail(strict=True, reason="G1: /paper executes blocked symbols without event veto")
async def test_paper_candidates_exclude_event_vetoed_symbols():
    signals = [_signal("BTC/USDT", 90.0), _signal("ETH/USDT", 80.0)]
    handler, service = _handler(signals)
    handler.trading_service.event_veto = SimpleNamespace(
        mode="enforce",
        blocked_assets=AsyncMock(return_value={"BTC": "hack"}),
        remember=MagicMock(),
    )
    update, context = _update()
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.paper_command(update, context)
    assert "BTC/USDT" not in _executed_symbols(service)


@pytest.mark.xfail(strict=True, reason="G1: /paper ignores the per-timeframe signal cap")
async def test_paper_candidates_respect_per_timeframe_cap():
    signals = [
        _signal("BTC/USDT", 90.0),
        _signal("ETH/USDT", 80.0),
        _signal("SOL/USDT", 70.0),
    ]
    handler, service = _handler(signals)
    handler.config_manager.get = MagicMock(
        side_effect=lambda key, default=None: 1 if key == "max_signals_per_timeframe" else default
    )
    update, context = _update()
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.paper_command(update, context)
    executed = _executed_symbols(service)
    assert len(executed) <= 1
