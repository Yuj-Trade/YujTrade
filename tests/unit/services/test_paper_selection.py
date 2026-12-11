from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.telegram_bot import TelegramBotHandler
from common.core import SignalType, TradingSignal
from config.logger import logger
from services.trading_service import TradingService
from strategy.signal_ranking import SignalRanking


def _signal(symbol, confidence, timeframe="1h"):
    return TradingSignal(
        symbol=symbol,
        signal_type=SignalType.BUY,
        entry_price=100.0,
        exit_price=140.0,
        stop_loss=80.0,
        timestamp=datetime.now(UTC),
        timeframe=timeframe,
        confidence_score=confidence,
        reasons=["test"],
        risk_reward_ratio=2.0,
        predicted_profit=40.0,
        volume_analysis={"volume_ratio": 2.0},
        market_context={"trend_strength": "STRONG"},
        dynamic_levels={},
    )


def _service(signals, *, per_tf_cap=1, event_veto=None):
    service = TradingService.__new__(TradingService)

    def config_get(key, default=None):
        if key == "max_signals_per_timeframe":
            return per_tf_cap
        return default

    service.config_manager = SimpleNamespace(get=config_get)
    service._cycle_log = logger
    service._run_id = "paper-test"
    service.portfolio_risk = None
    service.meta_label_service = SimpleNamespace(mode="off")
    service.event_veto = event_veto
    service.run_quick_analysis = AsyncMock(return_value=list(signals))
    service.execute_signal = AsyncMock(return_value={"ok": True})
    return service


def _enforce_veto(blocked):
    return SimpleNamespace(
        mode="enforce",
        blocked_assets=AsyncMock(return_value=dict(blocked)),
        remember=MagicMock(),
    )


def _handler(service):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.trading_service = service
    handler.config_manager = MagicMock()
    return handler


def _update():
    update = MagicMock(name="Update")
    update.message.reply_text = AsyncMock()
    context = MagicMock(name="Context")
    context.args = ["1h"]
    return update, context


def _executed_symbols(service):
    return [call.args[0].symbol for call in service.execute_signal.await_args_list]


async def test_paper_candidates_exclude_event_vetoed_symbols():
    signals = [_signal("BTC/USDT", 90.0), _signal("ETH/USDT", 80.0)]
    service = _service(signals, event_veto=_enforce_veto({"BTC": "hack"}))
    handler = _handler(service)
    update, context = _update()
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.paper_command(update, context)
    assert _executed_symbols(service) == ["ETH/USDT"]


async def test_paper_candidates_respect_per_timeframe_cap():
    signals = [
        _signal("BTC/USDT", 90.0),
        _signal("ETH/USDT", 80.0),
        _signal("SOL/USDT", 70.0),
    ]
    service = _service(signals)
    handler = _handler(service)
    update, context = _update()
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.paper_command(update, context)
    assert _executed_symbols(service) == ["BTC/USDT"]


async def test_select_candidates_order_matches_rank():
    signals = [
        _signal("SOL/USDT", 70.0, timeframe="4h"),
        _signal("BTC/USDT", 90.0, timeframe="1h"),
        _signal("ETH/USDT", 80.0, timeframe="1d"),
    ]
    service = _service(signals, per_tf_cap=5)
    result = await service._select_candidates(list(signals))
    expected = SignalRanking.rank_signals(list(signals))
    assert [signal.symbol for signal in result] == [signal.symbol for signal in expected]


async def test_select_candidates_matches_previous_selection_logic():
    signals = [
        _signal("BTC/USDT", 90.0),
        _signal("ETH/USDT", 85.0),
        _signal("SOL/USDT", 80.0),
        _signal("ADA/USDT", 75.0, timeframe="4h"),
    ]
    blocked = {"BTC": "hack"}
    service = _service(signals, per_tf_cap=1, event_veto=_enforce_veto(blocked))
    result = await service._select_candidates(list(signals))

    ranked = SignalRanking.rank_signals(list(signals))
    kept = [signal for signal in ranked if signal.symbol.split("/")[0].upper() not in blocked]
    seen = {}
    capped = []
    for signal in kept:
        count = seen.get(signal.timeframe, 0)
        if count < 1:
            capped.append(signal)
            seen[signal.timeframe] = count + 1
    expected = capped[:3]

    assert [signal.symbol for signal in result] == [signal.symbol for signal in expected]


async def test_enforce_event_veto_lookup_failure_blocks_all_candidates():
    signals = [_signal("BTC/USDT", 90.0), _signal("ETH/USDT", 80.0)]
    veto = SimpleNamespace(
        mode="enforce",
        blocked_assets=AsyncMock(side_effect=RuntimeError("event store down")),
        remember=MagicMock(),
    )
    service = _service(signals, per_tf_cap=5, event_veto=veto)
    result = await service._select_candidates(list(signals))
    assert result == []


async def test_shadow_event_veto_lookup_failure_keeps_ranked_candidates():
    signals = [_signal("BTC/USDT", 90.0), _signal("ETH/USDT", 80.0)]
    veto = SimpleNamespace(
        mode="shadow",
        blocked_assets=AsyncMock(side_effect=RuntimeError("event store down")),
        remember=MagicMock(),
    )
    service = _service(signals, per_tf_cap=5, event_veto=veto)
    result = await service._select_candidates(list(signals))
    assert [signal.symbol for signal in result] == ["BTC/USDT", "ETH/USDT"]


async def test_off_event_veto_never_looks_up_or_blocks():
    signals = [_signal("BTC/USDT", 90.0), _signal("ETH/USDT", 80.0)]
    veto = SimpleNamespace(
        mode="off",
        blocked_assets=AsyncMock(side_effect=RuntimeError("event store down")),
        remember=MagicMock(),
    )
    service = _service(signals, per_tf_cap=5, event_veto=veto)
    result = await service._select_candidates(list(signals))
    assert [signal.symbol for signal in result] == ["BTC/USDT", "ETH/USDT"]
    veto.blocked_assets.assert_not_awaited()


async def test_paper_command_uses_run_paper_candidates():
    service = SimpleNamespace(
        run_paper_candidates=AsyncMock(return_value=[]),
        execute_signal=AsyncMock(return_value={"ok": True}),
    )
    handler = _handler(service)
    update, context = _update()
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.paper_command(update, context)
    service.run_paper_candidates.assert_awaited_once_with(["1h"])
    service.execute_signal.assert_not_called()
