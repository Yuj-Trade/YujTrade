from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd
import pytest

import services.trading_service as trading_service_module
from app.profile_service import APPLIED_NOTE, ProfileService
from app.telegram_bot import TelegramBotHandler
from common.core import SignalType, TradingSignal
from config.logger import logger
from config.settings import ConfigManager
from services.trading_service import TradingService
from strategy.signal_tracker import make_signal_id
from trading.ledger import PaperLedger

_CLOCK = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)
_SIGNAL_TS = _CLOCK - timedelta(hours=2)


def _signal(
    symbol="BTC/USDT",
    confidence=90.0,
    timestamp=_SIGNAL_TS,
    side=SignalType.BUY,
    stop_loss=80.0,
    exit_price=140.0,
):
    risk = abs(100.0 - stop_loss)
    reward = abs(exit_price - 100.0)
    return TradingSignal(
        symbol=symbol,
        signal_type=side,
        entry_price=100.0,
        exit_price=exit_price,
        stop_loss=stop_loss,
        timestamp=timestamp,
        timeframe="1h",
        confidence_score=confidence,
        reasons=["trend"],
        risk_reward_ratio=reward / risk if risk > 0 else 3.0,
        predicted_profit=reward,
        volume_analysis={"volume_ratio": 2.0},
        market_context={"trend_strength": "STRONG"},
        dynamic_levels={},
    )


def _frame(clock, close=100.0, start=None):
    moment = start or (clock - timedelta(hours=2))
    return pd.DataFrame(
        [
            {
                "open": close,
                "high": close * 1.02,
                "low": close * 0.98,
                "close": close,
                "volume": 1e9,
            }
        ],
        index=[moment],
    )


def _target_frame(opened):
    rows = [(101.0, 99.0, 100.0, 1e9), (141.0, 99.0, 100.0, 1e9)]
    rows.extend([(101.0, 99.0, 100.0, 1e9)] * 10)
    return pd.DataFrame(
        [
            {"open": close, "high": high, "low": low, "close": close, "volume": volume}
            for high, low, close, volume in rows
        ],
        index=[opened + timedelta(hours=index) for index in range(len(rows))],
    )


class _Provider:
    def __init__(self, frames, range_frame=None, on_fetch=None):
        self.frames = frames
        self.range_frame = range_frame if range_frame is not None else pd.DataFrame()
        self.on_fetch = on_fetch

    async def fetch_ohlcv_data(self, symbol, timeframe, limit=500):
        if self.on_fetch is not None:
            await self.on_fetch(symbol)
        return self.frames[symbol].copy()

    async def fetch_ohlcv_range(self, symbol, timeframe, start, end):
        frame = self.range_frame
        return frame.copy() if isinstance(frame, pd.DataFrame) else frame


def _config(root, initial_cash=10000.0, **overrides):
    config = ConfigManager(
        config_path=str(root / "config.json"),
        weights_path=str(root / "weights.json"),
    )
    config.config.update(
        {
            "initial_cash": float(initial_cash),
            "paper_execution_enabled": True,
            "model_path": str(root / "models"),
            "prediction_trace_dir": str(root / "feature_vectors"),
            "feature_store_path": str(root / "feature_store.db"),
            "ohlcv_store_path": str(root / "ohlcv.db"),
            "weekly_report_state_path": str(root / "weekly.json"),
            "scheduler_db_path": str(root / "scheduler.db"),
        }
    )
    config.config.update(overrides)
    return config


async def _make_service(
    tmp_path,
    monkeypatch,
    clock,
    provider,
    initial_cash=10000.0,
    initialize=True,
    **overrides,
):
    root = tmp_path / "svc"
    root.mkdir(parents=True, exist_ok=True)
    config = _config(root, initial_cash=initial_cash, **overrides)
    ledger_path = root / "paper_ledger.db"
    monkeypatch.setattr(
        trading_service_module, "PaperLedger", lambda path=ledger_path: PaperLedger(path)
    )
    service = TradingService(
        market_data_provider=provider,
        config_manager=config,
        resource_manager=SimpleNamespace(
            get_redis_client=AsyncMock(return_value=None),
            _redis_client=None,
        ),
        clock=clock,
    )
    if initialize:
        await service.initialize()
    return service, config


async def _add_close(ledger, position_id, exit_at, net_pnl, entry_fee=0.0):
    await ledger.append_position_opened(
        position_id,
        f"sig-{position_id}",
        "BTC/USDT",
        "1h",
        "buy",
        1.0,
        100.0,
        90.0,
        120.0,
        entry_fee,
        exit_at - timedelta(minutes=5),
    )
    return await ledger.append_position_closed(
        position_id,
        100.0,
        "target" if net_pnl >= 0 else "stop",
        exit_at,
        0.0,
        0.0,
        net_pnl + entry_fee,
        exit_at,
    )


def _ledger_for(tmp_path):
    root = tmp_path / "svc"
    root.mkdir(parents=True, exist_ok=True)
    return PaperLedger(root / "paper_ledger.db")


def _clock_box(moment):
    current = [moment]
    return current, lambda: current[0]


async def test_daily_loss_39_percent_allows_and_40_percent_rejects(tmp_path, monkeypatch):
    allowed_root = tmp_path / "allowed"
    allowed_root.mkdir()
    allowed_ledger = _ledger_for(allowed_root)
    await _add_close(allowed_ledger, "loss-39", _CLOCK - timedelta(hours=1), -390.0)
    allowed_service, _ = await _make_service(
        allowed_root,
        monkeypatch,
        lambda: _CLOCK,
        _Provider({"BTC/USDT": _frame(_CLOCK)}),
    )
    allowed_amount, allowed_reason = await allowed_service.size_signal(_signal())
    assert allowed_reason == "ok"
    assert allowed_amount > 0.0

    rejected_root = tmp_path / "rejected"
    rejected_root.mkdir()
    rejected_ledger = _ledger_for(rejected_root)
    await _add_close(
        rejected_ledger, "loss-40", _CLOCK - timedelta(hours=1), -400.0, entry_fee=10.0
    )
    rejected_service, _ = await _make_service(
        rejected_root,
        monkeypatch,
        lambda: _CLOCK,
        _Provider({"BTC/USDT": _frame(_CLOCK)}),
    )
    rejected_amount, rejected_reason = await rejected_service.size_signal(_signal())
    assert rejected_amount == 0.0
    assert rejected_reason == "limit:daily_loss"
    assert rejected_service.risk_manager.daily_pnl == pytest.approx(-4.0)


async def test_daily_loss_resets_on_next_utc_day(tmp_path, monkeypatch):
    current, clock = _clock_box(_CLOCK)
    ledger = _ledger_for(tmp_path)
    await _add_close(ledger, "loss-40", _CLOCK - timedelta(hours=1), -400.0)
    service, _ = await _make_service(
        tmp_path,
        monkeypatch,
        clock,
        _Provider({"BTC/USDT": _frame(_CLOCK)}),
    )
    first_amount, first_reason = await service.size_signal(_signal())
    assert (first_amount, first_reason) == (0.0, "limit:daily_loss")

    current[0] = _CLOCK + timedelta(days=1)
    second_amount, second_reason = await service.size_signal(_signal())
    assert second_reason == "ok"
    assert second_amount > 0.0
    assert service.risk_manager.daily_pnl == pytest.approx(0.0)


async def test_weekly_loss_10_percent_rejects_and_next_iso_week_allows(tmp_path, monkeypatch):
    current, clock = _clock_box(datetime(2026, 1, 7, 12, 0, tzinfo=UTC))
    ledger = _ledger_for(tmp_path)
    await _add_close(ledger, "w1", datetime(2026, 1, 5, 10, 0, tzinfo=UTC), -390.0)
    await _add_close(ledger, "w2", datetime(2026, 1, 6, 10, 0, tzinfo=UTC), -384.0)
    await _add_close(ledger, "w3", datetime(2026, 1, 7, 10, 0, tzinfo=UTC), -226.0)
    service, _ = await _make_service(
        tmp_path,
        monkeypatch,
        clock,
        _Provider({"BTC/USDT": _frame(current[0])}),
    )
    first_amount, first_reason = await service.size_signal(_signal())
    assert (first_amount, first_reason) == (0.0, "limit:weekly_loss")
    assert service.risk_manager.weekly_pnl == pytest.approx(-10.0)

    current[0] = datetime(2026, 1, 12, 12, 0, tzinfo=UTC)
    second_amount, second_reason = await service.size_signal(_signal())
    assert second_reason == "ok"
    assert second_amount > 0.0
    assert service.risk_manager.weekly_pnl == pytest.approx(0.0)


async def test_drawdown_20_percent_rejects_and_survives_restart(tmp_path, monkeypatch):
    final_clock = datetime(2026, 2, 2, 12, 0, tzinfo=UTC)
    ledger = _ledger_for(tmp_path)
    await _add_close(ledger, "win", datetime(2026, 1, 5, 10, 0, tzinfo=UTC), 2000.0)
    for position_id, day, loss in (
        ("l1", datetime(2026, 1, 12, 10, 0, tzinfo=UTC), -400.0),
        ("l2", datetime(2026, 1, 13, 10, 0, tzinfo=UTC), -400.0),
        ("l3", datetime(2026, 1, 19, 10, 0, tzinfo=UTC), -400.0),
        ("l4", datetime(2026, 1, 20, 10, 0, tzinfo=UTC), -400.0),
        ("l5", datetime(2026, 1, 26, 10, 0, tzinfo=UTC), -400.0),
        ("l6", datetime(2026, 1, 27, 10, 0, tzinfo=UTC), -390.0),
        ("l7", datetime(2026, 2, 2, 10, 0, tzinfo=UTC), -10.0),
    ):
        await _add_close(ledger, position_id, day, loss)
    provider = _Provider({"BTC/USDT": _frame(final_clock)})
    service, _ = await _make_service(tmp_path, monkeypatch, lambda: final_clock, provider)
    amount, reason = await service.size_signal(_signal())
    assert (amount, reason) == (0.0, "limit:drawdown")
    assert service.risk_manager.equity_peak == pytest.approx(12000.0)
    assert service.risk_manager.drawdown_pct(9600.0) == pytest.approx(20.0)

    restarted, _ = await _make_service(tmp_path, monkeypatch, lambda: final_clock, provider)
    restarted_amount, restarted_reason = await restarted.size_signal(_signal())
    assert (restarted_amount, restarted_reason) == (0.0, "limit:drawdown")
    assert restarted.risk_manager.equity_peak == pytest.approx(12000.0)


async def test_stored_equity_snapshot_raises_the_peak_after_restart(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    service, _ = await _make_service(tmp_path, monkeypatch, lambda: _CLOCK, provider)
    result = await service.execute_signal(_signal(timestamp=_CLOCK - timedelta(hours=2)))
    assert result["ok"] is True
    await service._snapshot_equity({"BTC/USDT": 700.0})
    snapshots = await service.performance_ledger.load_equity_snapshots()
    stored_peak = snapshots[-1]
    expected_peak = 10000.0 - 5.0 * 100.05 - 5.0 * 100.05 * 0.001 + 5.0 * 700.0
    assert stored_peak == pytest.approx(expected_peak, abs=1e-6)

    amount, reason = await service.size_signal(_signal())
    assert (amount, reason) == (0.0, "limit:drawdown")
    assert service.risk_manager.equity_peak == pytest.approx(expected_peak, abs=1e-6)

    restarted, _ = await _make_service(tmp_path, monkeypatch, lambda: _CLOCK, provider)
    restarted_amount, restarted_reason = await restarted.size_signal(_signal())
    assert (restarted_amount, restarted_reason) == (0.0, "limit:drawdown")
    assert restarted.risk_manager.equity_peak == pytest.approx(expected_peak, abs=1e-6)


async def test_three_consecutive_losses_halve_size_and_one_win_restores_it(tmp_path, monkeypatch):
    ledger = _ledger_for(tmp_path)
    exit_at = _CLOCK - timedelta(hours=1)
    for position_id in ("a", "b", "c"):
        await _add_close(ledger, position_id, exit_at, -100.0)
    service, _ = await _make_service(
        tmp_path,
        monkeypatch,
        lambda: _CLOCK,
        _Provider({"BTC/USDT": _frame(_CLOCK)}),
    )
    streaked_amount, streaked_reason = await service.size_signal(_signal())
    assert streaked_reason == "ok"
    assert service.risk_manager.consecutive_losses == 3
    assert streaked_amount == pytest.approx(9700.0 * 0.01 / 20.0 * 0.5)

    await _add_close(ledger, "d", exit_at, 100.0)
    restored, _ = await _make_service(
        tmp_path,
        monkeypatch,
        lambda: _CLOCK,
        _Provider({"BTC/USDT": _frame(_CLOCK)}),
    )
    restored_amount, restored_reason = await restored.size_signal(_signal())
    assert restored_reason == "ok"
    assert restored.risk_manager.consecutive_losses == 0
    assert restored_amount == pytest.approx(9800.0 * 0.01 / 20.0)


async def test_weekly_loss_5_percent_halves_size(tmp_path, monkeypatch):
    clock = datetime(2026, 1, 6, 12, 0, tzinfo=UTC)
    ledger = _ledger_for(tmp_path)
    await _add_close(ledger, "w1", datetime(2026, 1, 5, 10, 0, tzinfo=UTC), -390.0)
    await _add_close(ledger, "w2", datetime(2026, 1, 6, 10, 0, tzinfo=UTC), -110.0)
    service, _ = await _make_service(
        tmp_path,
        monkeypatch,
        lambda: clock,
        _Provider({"BTC/USDT": _frame(clock)}),
    )
    amount, reason = await service.size_signal(_signal())
    assert reason == "ok"
    assert service.risk_manager.weekly_pnl == pytest.approx(-5.0)
    assert amount == pytest.approx(9500.0 * 0.01 / 20.0 * 0.5)


async def test_lowered_profile_limit_applies_without_restart_and_keeps_state(tmp_path, monkeypatch):
    ledger = _ledger_for(tmp_path)
    await _add_close(ledger, "loss", _CLOCK - timedelta(hours=1), -390.0)
    service, config = await _make_service(
        tmp_path,
        monkeypatch,
        lambda: _CLOCK,
        _Provider({"BTC/USDT": _frame(_CLOCK)}),
    )
    allowed_amount, allowed_reason = await service.size_signal(_signal())
    assert allowed_reason == "ok"
    assert allowed_amount > 0.0
    risk_manager = service.risk_manager
    state_before = (
        risk_manager.equity_peak,
        risk_manager.daily_pnl,
        risk_manager.weekly_pnl,
        risk_manager.consecutive_losses,
    )
    profile = ProfileService(config, service, history_path=tmp_path / "profile_history.json")
    ok, message, applied = profile.save("max_daily_loss_pct", "3.5")
    assert ok is True
    assert message == ""
    assert applied == APPLIED_NOTE
    assert service.risk_manager is risk_manager
    assert risk_manager.config.max_daily_loss_pct == 3.5
    assert (
        risk_manager.equity_peak,
        risk_manager.daily_pnl,
        risk_manager.weekly_pnl,
        risk_manager.consecutive_losses,
    ) == state_before

    rejected_amount, rejected_reason = await service.size_signal(_signal())
    assert (rejected_amount, rejected_reason) == (0.0, "limit:daily_loss")


async def test_second_candidate_in_one_paper_run_sees_current_state(tmp_path, monkeypatch):
    clock = _CLOCK
    provider = _Provider(
        {
            "BTC/USDT": _frame(clock),
            "ETH/USDT": _frame(clock),
        }
    )
    service, config = await _make_service(
        tmp_path,
        monkeypatch,
        lambda: clock,
        provider,
        max_signals_per_timeframe=2,
    )
    ledger = service.performance_ledger
    triggered = {"done": False}

    async def record_close_between_candidates(symbol):
        if symbol != "ETH/USDT" or triggered["done"]:
            return
        triggered["done"] = True
        await _add_close(ledger, "mid-run", clock - timedelta(hours=1), -400.0)

    provider.on_fetch = record_close_between_candidates
    service.run_quick_analysis = AsyncMock(
        return_value=[_signal("BTC/USDT", 90.0), _signal("ETH/USDT", 80.0)]
    )
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.trading_service = service
    handler.config_manager = config
    update = MagicMock(name="Update")
    update.message.reply_text = AsyncMock()
    context = MagicMock(name="Context")
    context.args = ["1h"]
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.paper_command(update, context)

    replies = [call.args[0] for call in update.message.reply_text.await_args_list]
    assert any("Paper order accepted: BTC/USDT 1h" in reply for reply in replies)
    assert any("Paper order rejected: ETH/USDT 1h" in reply for reply in replies)
    assert list(service.portfolio.positions.values())[0].symbol == "BTC/USDT"
    assert service.risk_manager.daily_pnl == pytest.approx(-4.0)


async def test_snapshots_are_written_after_fill_and_resolution(tmp_path, monkeypatch):
    clock = datetime.now(UTC).replace(microsecond=0)
    provider = _Provider({"BTC/USDT": _frame(clock)})
    service, _ = await _make_service(tmp_path, monkeypatch, lambda: clock, provider)
    result = await service.execute_signal(_signal(timestamp=clock - timedelta(hours=2)))
    assert result["ok"] is True
    expected_after_fill = 10000.0 - 5.0 * 100.05 - 5.0 * 100.05 * 0.001 + 5.0 * 100.0
    assert service.portfolio.equity({"BTC/USDT": 100.0}) == pytest.approx(
        expected_after_fill, abs=1e-6
    )
    after_fill = await service.performance_ledger.load_equity_snapshots()
    assert len(after_fill) == 1
    assert after_fill[0] == pytest.approx(expected_after_fill, abs=1e-6)

    opened = service.portfolio.positions[result["position_id"]].opened_at
    provider.range_frame = _target_frame(opened)
    closed = await service.resolve_open_paper_positions(opened + timedelta(hours=11))
    assert closed == 1
    after_resolution = await service.performance_ledger.load_equity_snapshots()
    assert len(after_resolution) == 2
    expected_after_resolution = service.portfolio.equity({"BTC/USDT": 100.0})
    assert expected_after_resolution > expected_after_fill
    assert after_resolution[-1] == pytest.approx(expected_after_resolution, abs=1e-6)


async def test_risk_state_unavailable_for_missing_ledger_and_read_error(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    service, _ = await _make_service(tmp_path, monkeypatch, lambda: _CLOCK, provider)
    service.performance_ledger = None
    assert await service.size_signal(_signal()) == (0.0, "risk_state_unavailable")

    service, _ = await _make_service(tmp_path / "read_error", monkeypatch, lambda: _CLOCK, provider)
    service.performance_ledger.load_closed_positions = AsyncMock(
        side_effect=RuntimeError("disk failure")
    )
    assert await service.size_signal(_signal()) == (0.0, "risk_state_unavailable")

    service, _ = await _make_service(
        tmp_path / "snapshot_error", monkeypatch, lambda: _CLOCK, provider
    )
    service.performance_ledger.load_equity_snapshots = AsyncMock(
        side_effect=RuntimeError("disk failure")
    )
    assert await service.size_signal(_signal()) == (0.0, "risk_state_unavailable")


async def test_non_positive_start_equity_is_unavailable(tmp_path, monkeypatch):
    ledger = _ledger_for(tmp_path)
    await _add_close(ledger, "wipe", _CLOCK - timedelta(days=1), -100.0)
    service, _ = await _make_service(
        tmp_path,
        monkeypatch,
        lambda: _CLOCK,
        _Provider({"BTC/USDT": _frame(_CLOCK)}),
        initial_cash=100.0,
    )
    assert await service.size_signal(_signal()) == (0.0, "risk_state_unavailable")


async def test_snapshot_equity_matches_portfolio_after_long_and_short_fills(tmp_path, monkeypatch):
    long_provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    long_service, _ = await _make_service(
        tmp_path / "long", monkeypatch, lambda: _CLOCK, long_provider
    )
    long_result = await long_service.execute_signal(_signal(timestamp=_CLOCK - timedelta(hours=2)))
    assert long_result["ok"] is True
    await long_service._snapshot_equity({"BTC/USDT": 120.0})
    long_snapshots = await long_service.performance_ledger.load_equity_snapshots()
    expected_long = 10000.0 - 5.0 * 100.05 - 5.0 * 100.05 * 0.001 + 5.0 * 120.0
    assert long_snapshots[-1] == pytest.approx(expected_long, abs=1e-6)
    assert long_snapshots[-1] == pytest.approx(
        long_service.portfolio.equity({"BTC/USDT": 120.0}), abs=1e-6
    )

    short_provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    short_service, _ = await _make_service(
        tmp_path / "short", monkeypatch, lambda: _CLOCK, short_provider
    )
    short_signal = _signal(
        timestamp=_CLOCK - timedelta(hours=2),
        side=SignalType.SELL,
        stop_loss=110.0,
        exit_price=70.0,
    )
    short_result = await short_service.execute_signal(short_signal)
    assert short_result["ok"] is True
    await short_service._snapshot_equity({"BTC/USDT": 80.0})
    short_snapshots = await short_service.performance_ledger.load_equity_snapshots()
    expected_short = 10000.0 - 10.0 * 99.95 - 10.0 * 99.95 * 0.001 + 10.0 * (2.0 * 99.95 - 80.0)
    assert short_snapshots[-1] == pytest.approx(expected_short, abs=1e-6)
    assert short_snapshots[-1] == pytest.approx(
        short_service.portfolio.equity({"BTC/USDT": 80.0}), abs=1e-6
    )


@pytest.mark.parametrize(
    ("case", "specs", "marks"),
    [
        ("long_above_entry", [(SignalType.BUY, 90.0, 130.0)], {"BTC/USDT": 120.0}),
        ("long_below_entry", [(SignalType.BUY, 90.0, 130.0)], {"BTC/USDT": 80.0}),
        ("short_below_entry", [(SignalType.SELL, 110.0, 70.0)], {"BTC/USDT": 80.0}),
        ("short_above_entry", [(SignalType.SELL, 110.0, 70.0)], {"BTC/USDT": 120.0}),
        (
            "mixed",
            [(SignalType.BUY, 90.0, 130.0), (SignalType.SELL, 110.0, 70.0)],
            {"BTC/USDT": 115.0},
        ),
        (
            "several",
            [
                (SignalType.BUY, 90.0, 130.0),
                (SignalType.BUY, 90.0, 1000.0),
                (SignalType.SELL, 110.0, 70.0),
            ],
            {"BTC/USDT": 90.0},
        ),
    ],
)
async def test_snapshot_equity_matches_portfolio_equity(tmp_path, monkeypatch, case, specs, marks):
    provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    service, _ = await _make_service(tmp_path / case, monkeypatch, lambda: _CLOCK, provider)
    for index, (side, stop_loss, exit_price) in enumerate(specs):
        result = await service.execute_signal(
            _signal(
                timestamp=_CLOCK - timedelta(hours=2 + index),
                side=side,
                stop_loss=stop_loss,
                exit_price=exit_price,
            )
        )
        assert result["ok"] is True
    await service._snapshot_equity(marks)
    snapshots = await service.performance_ledger.load_equity_snapshots()
    assert snapshots[-1] == pytest.approx(service.portfolio.equity(marks), abs=1e-6)


async def test_snapshot_equity_after_a_partial_close_set(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    service, _ = await _make_service(tmp_path, monkeypatch, lambda: _CLOCK, provider)
    position_ids = []
    for index, exit_price in enumerate((130.0, 1000.0, 1000.0)):
        result = await service.execute_signal(
            _signal(
                timestamp=_CLOCK - timedelta(hours=2 + index),
                stop_loss=90.0,
                exit_price=exit_price,
            )
        )
        assert result["ok"] is True
        position_ids.append(result["position_id"])
    first_opened = service.portfolio.positions[position_ids[0]].opened_at
    provider.frames["BTC/USDT"] = _frame(_CLOCK, close=150.0)
    provider.range_frame = _target_frame(first_opened)
    closed = await service.resolve_open_paper_positions(first_opened + timedelta(hours=11))
    assert closed == 1
    marks = {"BTC/USDT": 150.0}
    snapshots = await service.performance_ledger.load_equity_snapshots()
    assert snapshots[-1] == pytest.approx(service.portfolio.equity(marks), abs=1e-6)


async def test_snapshot_equity_values_missing_mark_at_entry_and_logs(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    service, _ = await _make_service(tmp_path, monkeypatch, lambda: _CLOCK, provider)
    result = await service.execute_signal(_signal(timestamp=_CLOCK - timedelta(hours=2)))
    assert result["ok"] is True
    position = service.portfolio.positions[result["position_id"]]
    provider.frames["BTC/USDT"] = pd.DataFrame()
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        await service._snapshot_equity({})
    finally:
        logger.remove(handler_id)
    expected = service.portfolio.cash + position.quantity * position.entry_price
    snapshots = await service.performance_ledger.load_equity_snapshots()
    assert snapshots[-1] == pytest.approx(expected, abs=1e-6)
    assert snapshots[-1] == pytest.approx(service.portfolio.equity({}), abs=1e-6)
    assert any("Missing mark price" in event and "BTC/USDT" in event for event in events)


async def test_five_long_marks_at_200_close_one_then_restart_rejects_drawdown(
    tmp_path, monkeypatch
):
    provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    service, _ = await _make_service(tmp_path, monkeypatch, lambda: _CLOCK, provider)
    position_ids = []
    for index in range(5):
        result = await service.execute_signal(
            _signal(
                timestamp=_CLOCK - timedelta(hours=2 + index),
                stop_loss=90.0,
                exit_price=130.0 if index == 0 else 1000.0,
            )
        )
        assert result["ok"] is True
        position_ids.append(result["position_id"])
    assert len(service.portfolio.positions) == 5
    first_opened = service.portfolio.positions[position_ids[0]].opened_at
    provider.frames["BTC/USDT"] = _frame(_CLOCK, close=200.0)
    provider.range_frame = _target_frame(first_opened)
    closed = await service.resolve_open_paper_positions(first_opened + timedelta(hours=11))
    assert closed == 1
    expected_peak = service.portfolio.equity({"BTC/USDT": 200.0})
    assert expected_peak > 14000.0
    snapshots = await service.performance_ledger.load_equity_snapshots()
    assert snapshots[-1] == pytest.approx(expected_peak, abs=1e-6)

    restart_provider = _Provider({"BTC/USDT": _frame(_CLOCK, close=100.0)})
    restarted, _ = await _make_service(tmp_path, monkeypatch, lambda: _CLOCK, restart_provider)
    assert len(restarted.portfolio.positions) == 4
    amount, reason = await restarted.size_signal(_signal(timestamp=_CLOCK - timedelta(hours=10)))
    assert (amount, reason) == (0.0, "limit:drawdown")
    assert restarted.risk_manager.equity_peak == pytest.approx(expected_peak, abs=1e-6)


async def test_size_signal_fails_closed_after_rehydration_error_and_recovers(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    service, _ = await _make_service(
        tmp_path, monkeypatch, lambda: _CLOCK, provider, initialize=False
    )
    ledger = service.performance_ledger
    ledger.load_open_positions = AsyncMock(side_effect=RuntimeError("disk failure"))
    await service.initialize()
    assert service._paper_positions_error == "disk failure"
    assert await service.size_signal(_signal()) == (0.0, "portfolio_state_unavailable")
    assert await service.execute_signal(_signal()) == {
        "ok": False,
        "reason": "portfolio_state_unavailable",
    }
    del ledger.load_open_positions
    assert await service.rehydrate_paper_positions() == 0
    assert service._paper_positions_error is None
    amount, reason = await service.size_signal(_signal())
    assert reason == "ok"
    assert amount > 0.0


async def test_exchange_execute_refuses_until_portfolio_state_is_rehydrated(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame(_CLOCK)})
    service, config = await _make_service(
        tmp_path, monkeypatch, lambda: _CLOCK, provider, initialize=False
    )
    ledger = service.performance_ledger
    ledger.load_open_positions = AsyncMock(side_effect=RuntimeError("disk failure"))
    await service.initialize()
    signal = _signal(timestamp=_CLOCK - timedelta(hours=2))
    service.run_quick_analysis = AsyncMock(return_value=[signal])
    exchange = SimpleNamespace(
        preview_gate=AsyncMock(return_value=("sandbox", "ok")),
        submit_signal=AsyncMock(
            return_value=SimpleNamespace(ok=True, mode="sandbox", status="submitted", reason="ok")
        ),
    )
    service.exchange_service = exchange
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.trading_service = service
    handler.config_manager = config
    context = MagicMock(name="Context")
    context.args = [
        "binance",
        make_signal_id(signal.symbol, signal.timeframe, signal.timestamp, signal.signal_type.value),
    ]
    refused_update = MagicMock(name="Update")
    refused_update.message.reply_text = AsyncMock()
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.exchange_execute_command(refused_update, context)
    refused_replies = [
        call.args[0].replace("\\", "") for call in refused_update.message.reply_text.await_args_list
    ]
    assert any(
        "Exchange execution refused: portfolio_state_unavailable" in reply
        for reply in refused_replies
    )
    exchange.preview_gate.assert_not_awaited()
    exchange.submit_signal.assert_not_awaited()

    del ledger.load_open_positions
    assert await service.rehydrate_paper_positions() == 0
    accepted_update = MagicMock(name="Update")
    accepted_update.message.reply_text = AsyncMock()
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        await handler.exchange_execute_command(accepted_update, context)
    exchange.preview_gate.assert_awaited_once_with("binance")
    exchange.submit_signal.assert_awaited_once()
    assert exchange.submit_signal.await_args.kwargs["amount"] > 0.0
