import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pandas as pd
import pytest

import services.trading_service as trading_service_module
from config.logger import logger
from config.settings import ConfigManager
from features.feature_store import FeatureStore, canonical_feature_set_hash
from services.trading_service import TradingService, _build_feature_store
from strategy.signal_tracker import SignalTracker
from trading.ledger import PaperLedger

ROOT = Path(__file__).resolve().parents[3]


def _load_train_module():
    spec = importlib.util.spec_from_file_location(
        "train_meta_label_feature_loop", ROOT / "scripts" / "train_meta_label.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _config(root, feature_store_enabled=True):
    root.mkdir(parents=True, exist_ok=True)
    config = ConfigManager(
        config_path=str(root / "config.json"),
        weights_path=str(root / "weights.json"),
    )
    config.config.update(
        {
            "feature_store_enabled": feature_store_enabled,
            "feature_store_path": str(root / "feature_store.db"),
            "model_path": str(root / "models"),
            "prediction_trace_dir": str(root / "feature_vectors"),
            "ohlcv_store_path": str(root / "ohlcv.db"),
            "scheduler_db_path": str(root / "scheduler.db"),
            "weekly_report_state_path": str(root / "weekly.json"),
        }
    )
    return config


def _frame(base, closes):
    index = [base + timedelta(hours=offset) for offset in range(len(closes))]
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": [1.0] * len(closes),
        },
        index=pd.DatetimeIndex(index),
    )


class _Provider:
    def __init__(self, frames):
        self.frames = frames

    async def fetch_ohlcv_data(self, symbol, timeframe, limit=500):
        frame = self.frames[symbol]
        if isinstance(frame, Exception):
            raise frame
        return frame.copy()

    async def fetch_ohlcv_range(self, symbol, timeframe, start, end):
        return pd.DataFrame()


async def _service(root, config, monkeypatch, provider, store, clock=None):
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
        feature_store=store,
        clock=clock,
    )
    service.signal_tracker = SignalTracker(storage_path=str(root / "signal_history.json"))
    await service.initialize()
    return service


async def test_reconciliation_labels_pending_vectors_and_train_reader_returns_row(
    tmp_path, monkeypatch
):
    root = tmp_path / "svc"
    config = _config(root)
    store = _build_feature_store(config)
    base = (datetime.now(UTC) - timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    await store.record_vector(
        "BTC/USDT", "1h", base, ["close", "rsi"], {"close": 100.0, "rsi": 50.0}
    )
    frame = _frame(base, [100.0, 105.0, 110.0])
    open_time = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    frame.loc[open_time] = {
        "open": 999.0,
        "high": 999.0,
        "low": 999.0,
        "close": 999.0,
        "volume": 1.0,
    }
    provider = _Provider({"BTC/USDT": frame})
    service = await _service(root, config, monkeypatch, provider, store)

    resolved = await service.reconcile_pending_signals()

    assert resolved == 0
    assert await store.count_labeled("BTC/USDT", "1h", ["close", "rsi"]) == 1
    training = await store.training_frame(
        "BTC/USDT", "1h", ["close", "rsi"], label_before=datetime.now(UTC)
    )
    assert len(training) == 1
    assert training.index[0] == pd.Timestamp(base)
    assert training["label_close"].iloc[0] == pytest.approx(105.0)
    assert training["close"].iloc[0] == pytest.approx(100.0)
    module = _load_train_module()
    stamp = base.strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")
    stored = await module._stored_vectors(store.path, [("sig-1", "BTC/USDT", "1h", stamp)])
    assert stored == {
        "sig-1": (
            {"close": 100.0, "rsi": 50.0},
            canonical_feature_set_hash(["close", "rsi"]),
        )
    }


async def test_a_second_reconciliation_writes_nothing(tmp_path, monkeypatch):
    root = tmp_path / "svc"
    config = _config(root)
    store = _build_feature_store(config)
    base = (datetime.now(UTC) - timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    await store.record_vector("BTC/USDT", "1h", base, ["close"], {"close": 100.0})
    frame = _frame(base, [100.0, 105.0])
    provider = _Provider({"BTC/USDT": frame})
    service = await _service(root, config, monkeypatch, provider, store)

    await service.reconcile_pending_signals()
    first = await store.count_labeled("BTC/USDT", "1h", ["close"])
    pending_after_first = await store.pending_pairs()
    await service.reconcile_pending_signals()
    second = await store.count_labeled("BTC/USDT", "1h", ["close"])
    direct = await store.label_pending("BTC/USDT", "1h", frame)

    assert first == 1
    assert pending_after_first == []
    assert second == 1
    assert direct == 0


async def test_only_closed_candles_are_labeled(tmp_path, monkeypatch):
    root = tmp_path / "svc"
    config = _config(root)
    store = _build_feature_store(config)
    clock = datetime(2026, 1, 5, 12, 30, tzinfo=UTC)
    base = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
    await store.record_vector("BTC/USDT", "1h", base, ["close"], {"close": 100.0})
    await store.record_vector(
        "BTC/USDT", "1h", base + timedelta(hours=1), ["close"], {"close": 105.0}
    )
    frame = _frame(base, [100.0, 105.0, 999.0])
    provider = _Provider({"BTC/USDT": frame})
    service = await _service(root, config, monkeypatch, provider, store, clock=lambda: clock)

    closed = await service._closed_candles("BTC/USDT", "1h")
    await service.reconcile_pending_signals()

    assert list(closed.index) == [pd.Timestamp(base), pd.Timestamp(base + timedelta(hours=1))]
    assert await store.count_labeled("BTC/USDT", "1h", ["close"]) == 1
    training = await store.training_frame(
        "BTC/USDT", "1h", ["close"], label_before=datetime(2026, 1, 5, 13, tzinfo=UTC)
    )
    assert len(training) == 1
    assert training["label_close"].iloc[0] == pytest.approx(105.0)
    assert await store.pending_pairs() == [("BTC/USDT", "1h")]


async def test_a_labeling_failure_is_logged_and_the_loop_continues(tmp_path, monkeypatch):
    root = tmp_path / "svc"
    config = _config(root)
    store = _build_feature_store(config)
    base = (datetime.now(UTC) - timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    await store.record_vector("BTC/USDT", "1h", base, ["close"], {"close": 100.0})
    await store.record_vector("ETH/USDT", "1h", base, ["close"], {"close": 200.0})
    provider = _Provider(
        {
            "BTC/USDT": RuntimeError("feed down"),
            "ETH/USDT": _frame(base, [200.0, 205.0]),
        }
    )
    service = await _service(root, config, monkeypatch, provider, store)
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        await service.reconcile_pending_signals()
    finally:
        logger.remove(handler_id)

    assert await store.count_labeled("ETH/USDT", "1h", ["close"]) == 1
    assert await store.count_labeled("BTC/USDT", "1h", ["close"]) == 0
    assert any("Feature labeling failed for BTC/USDT-1h" in event for event in events)


async def test_with_the_flag_false_nothing_is_written(tmp_path, monkeypatch):
    root = tmp_path / "svc"
    config = _config(root, feature_store_enabled=False)
    base = (datetime.now(UTC) - timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    provider = _Provider({"BTC/USDT": _frame(base, [100.0, 105.0])})
    service = await _service(root, config, monkeypatch, provider, None)

    assert _build_feature_store(config) is None
    await service.reconcile_pending_signals()
    assert not (root / "feature_store.db").exists()


async def test_flag_false_blocks_labeling_even_with_a_store_present(tmp_path, monkeypatch):
    root = tmp_path / "svc"
    config = _config(root, feature_store_enabled=False)
    store = FeatureStore(root / "feature_store.db")
    base = (datetime.now(UTC) - timedelta(days=2)).replace(minute=0, second=0, microsecond=0)
    await store.record_vector("BTC/USDT", "1h", base, ["close"], {"close": 100.0})
    provider = _Provider({"BTC/USDT": _frame(base, [100.0, 105.0])})
    service = await _service(root, config, monkeypatch, provider, store)

    await service.reconcile_pending_signals()

    assert await store.count_labeled("BTC/USDT", "1h", ["close"]) == 0
    assert await store.pending_pairs() == [("BTC/USDT", "1h")]
