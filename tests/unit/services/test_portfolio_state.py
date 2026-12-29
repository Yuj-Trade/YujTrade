from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pandas as pd
import pytest

import services.trading_service as trading_service_module
from common.core import SignalType, TradingSignal
from config.settings import ConfigManager
from services.trading_service import TradingService
from strategy.signal_tracker import make_signal_id
from trading.ledger import PaperLedger

_NOW = datetime.now(UTC)
_CLOSED = _NOW.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)


def _signal(symbol="BTC/USDT", side=SignalType.BUY, entry=100.0, stop=90.0, target=120.0):
    return TradingSignal(
        symbol=symbol,
        signal_type=side,
        entry_price=entry,
        exit_price=target,
        stop_loss=stop,
        timestamp=_CLOSED,
        timeframe="1h",
        confidence_score=90.0,
        reasons=["trend"],
        risk_reward_ratio=3.0,
        predicted_profit=abs(target - entry),
        volume_analysis={"volume_ratio": 2.0},
        market_context={"trend_strength": "STRONG"},
        dynamic_levels={},
    )


def _frame(rows, start=_CLOSED):
    return pd.DataFrame(
        [
            {"open": close, "high": high, "low": low, "close": close, "volume": volume}
            for high, low, close, volume in rows
        ],
        index=[start + timedelta(hours=index) for index in range(len(rows))],
    )


class _Provider:
    def __init__(self, frames, range_frame=None):
        self.frames = frames
        self.range_frame = range_frame if range_frame is not None else pd.DataFrame()

    async def fetch_ohlcv_data(self, symbol, timeframe, limit=500):
        return self.frames[symbol].copy()

    async def fetch_ohlcv_range(self, symbol, timeframe, start, end):
        frame = self.range_frame
        return frame.copy() if isinstance(frame, pd.DataFrame) else frame


def _service(tmp_path, monkeypatch, provider, *, initial_cash=10000.0):
    config = ConfigManager(
        config_path=str(tmp_path / "config.json"),
        weights_path=str(tmp_path / "weights.json"),
    )
    config.config.update(
        {
            "initial_cash": float(initial_cash),
            "paper_execution_enabled": True,
            "model_path": str(tmp_path / "models"),
            "prediction_trace_dir": str(tmp_path / "feature_vectors"),
            "feature_store_path": str(tmp_path / "feature_store.db"),
            "ohlcv_store_path": str(tmp_path / "ohlcv.db"),
            "weekly_report_state_path": str(tmp_path / "weekly.json"),
            "scheduler_db_path": str(tmp_path / "scheduler.db"),
        }
    )
    ledger_path = tmp_path / "paper_ledger.db"
    monkeypatch.setattr(trading_service_module, "PaperLedger", lambda: PaperLedger(ledger_path))
    return TradingService(
        market_data_provider=provider,
        config_manager=config,
        resource_manager=SimpleNamespace(
            get_redis_client=AsyncMock(return_value=None),
            _redis_client=None,
        ),
    )


def _state(service):
    positions = {}
    for position_id, position in service.portfolio.positions.items():
        positions[position_id] = {
            "symbol": position.symbol,
            "side": position.side,
            "quantity": position.quantity,
            "entry_price": position.entry_price,
            "stop_loss": position.stop_loss,
            "take_profit": position.take_profit,
            "opened_at": position.opened_at,
            "signal_id": position.signal_id,
            "timeframe": position.timeframe,
            "fees_paid": position.fees_paid,
            "risk_amount": position.risk_amount,
        }
    return {
        "cash": service.portfolio.cash,
        "realized_pnl": service.portfolio.realized_pnl,
        "positions": positions,
    }


def _assert_same_state(left, right):
    assert left["cash"] == pytest.approx(right["cash"], abs=1e-6)
    assert left["realized_pnl"] == pytest.approx(right["realized_pnl"], abs=1e-6)
    assert set(left["positions"]) == set(right["positions"])
    for position_id, expected in left["positions"].items():
        actual = right["positions"][position_id]
        assert actual["symbol"] == expected["symbol"]
        assert actual["side"] is expected["side"]
        assert actual["quantity"] == pytest.approx(expected["quantity"], abs=1e-6)
        assert actual["entry_price"] == pytest.approx(expected["entry_price"], abs=1e-6)
        assert actual["stop_loss"] == pytest.approx(expected["stop_loss"], abs=1e-6)
        assert actual["take_profit"] == pytest.approx(expected["take_profit"], abs=1e-6)
        assert actual["opened_at"] == expected["opened_at"]
        assert actual["signal_id"] == expected["signal_id"]
        assert actual["timeframe"] == expected["timeframe"]
        assert actual["fees_paid"] == pytest.approx(expected["fees_paid"], abs=1e-6)
        assert actual["risk_amount"] == pytest.approx(expected["risk_amount"], abs=1e-6)


def _target_candles(opened, hit_index=1):
    rows = [(101.0, 99.0, 100.0, 1e9)] * hit_index
    rows.append((121.0, 99.0, 100.0, 1e9))
    rows.extend([(101.0, 99.0, 100.0, 1e9)] * (12 - hit_index))
    return _frame(rows, start=opened)


def _stop_candles(opened):
    rows = [(101.0, 99.0, 100.0, 1e9), (101.0, 89.0, 100.0, 1e9)]
    rows.extend([(101.0, 99.0, 100.0, 1e9)] * 11)
    return _frame(rows, start=opened)


async def _restarted_state(tmp_path, monkeypatch, provider, *, initial_cash=10000.0):
    restarted = _service(tmp_path, monkeypatch, provider, initial_cash=initial_cash)
    await restarted.initialize()
    return restarted, _state(restarted)


async def test_restored_state_equals_pre_restart_for_empty_ledger(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    before = _state(service)

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider)

    _assert_same_state(before, after)
    assert restarted.portfolio.cash == pytest.approx(10000.0)


async def test_restored_state_equals_pre_restart_for_open_long(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    before = _state(service)
    position = service.portfolio.positions[result["position_id"]]
    assert before["cash"] == pytest.approx(
        10000.0 - position.quantity * position.entry_price - result["fee"]
    )

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider)

    _assert_same_state(before, after)
    equity = restarted.portfolio.equity({position.symbol: position.entry_price})
    assert equity == pytest.approx(10000.0 - result["fee"], abs=1e-6)


async def test_restored_state_equals_pre_restart_for_open_short(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(
        _signal(side=SignalType.SELL, entry=100.0, stop=110.0, target=80.0)
    )
    assert result["ok"] is True
    before = _state(service)
    position = service.portfolio.positions[result["position_id"]]
    assert position.side.value == "short"
    assert before["cash"] == pytest.approx(
        10000.0 - position.quantity * position.entry_price - result["fee"]
    )

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider)

    _assert_same_state(before, after)
    equity = restarted.portfolio.equity({position.symbol: position.entry_price})
    assert equity == pytest.approx(10000.0 - result["fee"], abs=1e-6)


async def test_restored_state_equals_pre_restart_for_mixed_book(tmp_path, monkeypatch):
    frame = _frame([(101.0, 99.0, 100.0, 1e9)])
    provider = _Provider({"BTC/USDT": frame, "ETH/USDT": frame})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    first = await service.execute_signal(_signal(symbol="BTC/USDT"))
    second = await service.execute_signal(
        _signal(symbol="ETH/USDT", side=SignalType.SELL, entry=100.0, stop=110.0, target=80.0)
    )
    assert first["ok"] is True
    assert second["ok"] is True
    before = _state(service)
    assert len(before["positions"]) == 2

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider)

    _assert_same_state(before, after)
    assert len(restarted.portfolio.positions) == 2


async def test_restored_state_equals_pre_restart_for_partial_fill(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(121.0, 99.0, 100.0, 5.0)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    assert 0.0 < result["fill_ratio"] < 1.0
    before = _state(service)

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider)

    _assert_same_state(before, after)
    position = restarted.portfolio.positions[result["position_id"]]
    assert position.quantity == pytest.approx(result["filled_quantity"])


async def test_restored_state_equals_pre_restart_for_closed_win(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    opened = service.portfolio.positions[result["position_id"]].opened_at
    provider.range_frame = _target_candles(opened)
    closed = await service.resolve_open_paper_positions(opened + timedelta(hours=11))
    assert closed == 1
    before = _state(service)
    assert before["positions"] == {}
    assert before["realized_pnl"] > 0.0

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider)

    _assert_same_state(before, after)
    assert restarted.portfolio.cash == pytest.approx(before["cash"])


async def test_restored_state_equals_pre_restart_for_closed_loss(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    opened = service.portfolio.positions[result["position_id"]].opened_at
    provider.range_frame = _stop_candles(opened)
    closed = await service.resolve_open_paper_positions(opened + timedelta(hours=11))
    assert closed == 1
    before = _state(service)
    assert before["positions"] == {}
    assert before["realized_pnl"] < 0.0

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider)

    _assert_same_state(before, after)


async def test_restored_state_equals_pre_restart_when_funding_was_charged(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    opened = service.portfolio.positions[result["position_id"]].opened_at
    provider.range_frame = _target_candles(opened, hit_index=5)
    closed = await service.resolve_open_paper_positions(opened + timedelta(hours=11))
    assert closed == 1
    rows = await service.performance_ledger.load_closed_positions()
    assert rows[0]["funding"] > 0.0
    before = _state(service)

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider)

    _assert_same_state(before, after)


async def test_new_closed_row_stores_exit_fee_and_funding_separately(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    position = service.portfolio.positions[result["position_id"]]
    opened = position.opened_at
    provider.range_frame = _target_candles(opened, hit_index=5)
    closed = await service.resolve_open_paper_positions(opened + timedelta(hours=11))
    assert closed == 1

    rows = await service.performance_ledger.load_closed_positions()

    assert len(rows) == 1
    row = rows[0]
    expected_exit_fee = 120.0 * position.quantity * 0.001
    assert row["fee"] == pytest.approx(expected_exit_fee)
    assert row["funding"] > 0.0
    assert row["fee"] != pytest.approx(row["funding"])
    assert row["entry_fee"] == pytest.approx(result["fee"])
    assert row["pnl"] == pytest.approx(
        (120.0 - position.entry_price) * position.quantity - row["fee"] - row["funding"]
    )


async def test_old_closed_rows_are_not_rewritten_and_reconstruct_from_pnl_and_entry_fee(
    tmp_path, monkeypatch
):
    ledger_path = tmp_path / "paper_ledger.db"
    ledger = PaperLedger(ledger_path)
    opened_at = datetime(2026, 1, 1, tzinfo=UTC)
    await ledger.append_position_opened(
        "old-1", "sig-old", "BTC/USDT", "1h", "buy", 2.0, 100.0, 90.0, 120.0, 1.0, opened_at
    )
    await ledger.append_position_closed(
        "old-1",
        110.0,
        "target",
        opened_at + timedelta(hours=2),
        5.0,
        5.0,
        9.0,
        opened_at + timedelta(hours=2),
    )
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()

    rows = await service.performance_ledger.load_closed_positions()

    assert rows[0]["fee"] == pytest.approx(5.0)
    assert rows[0]["funding"] == pytest.approx(5.0)
    assert rows[0]["pnl"] == pytest.approx(9.0)
    assert rows[0]["entry_fee"] == pytest.approx(1.0)
    assert service.portfolio.cash == pytest.approx(10000.0 + 9.0 - 1.0)
    assert service.portfolio.realized_pnl == pytest.approx(9.0 - 1.0)


async def test_restoring_twice_changes_nothing(tmp_path, monkeypatch):
    frame = _frame([(101.0, 99.0, 100.0, 1e9)])
    provider = _Provider({"BTC/USDT": frame, "ETH/USDT": frame})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    ledger = service.performance_ledger
    await ledger.append_position_opened(
        "closed-eth", "sig-eth", "ETH/USDT", "1h", "buy", 1.0, 100.0, 90.0, 120.0, 0.5, _NOW
    )
    await ledger.append_position_closed("closed-eth", 110.0, "target", _NOW, 1.0, 0.0, 9.5, _NOW)

    restarted = _service(tmp_path, monkeypatch, provider)
    await restarted.initialize()
    before = _state(restarted)
    assert await restarted.rehydrate_paper_positions() == 0
    _assert_same_state(before, _state(restarted))
    restarted._paper_positions_ready = False
    assert await restarted.rehydrate_paper_positions() == 1
    _assert_same_state(before, _state(restarted))


@pytest.mark.parametrize("failing_method", ["load_open_positions", "load_closed_positions"])
async def test_a_ledger_read_error_blocks_new_entries(tmp_path, monkeypatch, failing_method):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    ledger_path = tmp_path / "paper_ledger.db"
    seed = PaperLedger(ledger_path)
    await seed.append_position_opened(
        "existing", "sig-existing", "ETH/USDT", "1h", "buy", 1.0, 100.0, 90.0, 120.0, 0.5, _NOW
    )
    service = _service(tmp_path, monkeypatch, provider)
    ledger = service.performance_ledger
    setattr(ledger, failing_method, AsyncMock(side_effect=RuntimeError("disk failure")))

    await service.initialize()
    signal = _signal()
    result = await service.execute_signal(signal)

    assert result == {"ok": False, "reason": "portfolio_state_unavailable"}
    assert service.portfolio.cash == pytest.approx(10000.0)
    assert service.portfolio.positions == {}
    signal_id = make_signal_id(
        signal.symbol, signal.timeframe, signal.timestamp, signal.signal_type.value
    )
    assert await ledger.has_order(signal_id) is False


async def test_a_restored_position_resolves_exactly_once(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    opened = service.portfolio.positions[result["position_id"]].opened_at

    restart_provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    restarted = _service(tmp_path, monkeypatch, restart_provider)
    await restarted.initialize()
    assert result["position_id"] in restarted.portfolio.positions
    restart_provider.range_frame = _target_candles(opened)
    now = opened + timedelta(hours=11)

    assert await restarted.resolve_open_paper_positions(now) == 1
    assert await restarted.resolve_open_paper_positions(now) == 0
    assert await restarted.performance_ledger.load_open_positions() == []
    assert len(await restarted.performance_ledger.load_closed_positions()) == 1
    after = _state(restarted)

    third_provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    third = _service(tmp_path, monkeypatch, third_provider)
    await third.initialize()
    assert third.portfolio.positions == {}
    assert len(await third.performance_ledger.load_closed_positions()) == 1
    _assert_same_state(after, _state(third))


async def test_changing_initial_cash_changes_reconstructed_cash_not_realized(tmp_path, monkeypatch):
    provider = _Provider({"BTC/USDT": _frame([(101.0, 99.0, 100.0, 1e9)])})
    service = _service(tmp_path, monkeypatch, provider)
    await service.initialize()
    result = await service.execute_signal(_signal())
    assert result["ok"] is True
    opened = service.portfolio.positions[result["position_id"]].opened_at
    provider.range_frame = _target_candles(opened)
    assert await service.resolve_open_paper_positions(opened + timedelta(hours=11)) == 1
    before = _state(service)

    restarted, after = await _restarted_state(tmp_path, monkeypatch, provider, initial_cash=20000.0)

    assert after["cash"] == pytest.approx(before["cash"] + 10000.0, abs=1e-6)
    assert after["realized_pnl"] == pytest.approx(before["realized_pnl"], abs=1e-6)
    assert restarted.portfolio.cash == pytest.approx(after["cash"])
