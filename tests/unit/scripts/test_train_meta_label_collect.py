import importlib.util
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from features.feature_store import _SCHEMA as FEATURE_STORE_SCHEMA
from features.feature_store import canonical_feature_set_hash

ROOT = Path(__file__).resolve().parents[3]


def _load_train_module():
    spec = importlib.util.spec_from_file_location(
        "train_meta_label_under_test", ROOT / "scripts" / "train_meta_label.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeLedger:
    resolutions = []

    async def load_labeled_resolutions(self):
        return list(self.resolutions)


class _FakeTracker:
    def __init__(self, history):
        self.history = history


def _stamp(index):
    moment = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=index)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


async def test_collect_rows_keeps_only_largest_hash_group(tmp_path, monkeypatch):
    module = _load_train_module()
    store_path = tmp_path / "feature_store.db"
    connection = sqlite3.connect(store_path)
    connection.executescript(FEATURE_STORE_SCHEMA)
    hash_a = canonical_feature_set_hash(["f1"])
    hash_b = canonical_feature_set_hash(["f1", "f2"])
    resolutions = []
    history = {}
    for index in range(9):
        signal_id = f"sig-{index}"
        stamp = _stamp(index)
        resolutions.append({"signal_id": signal_id, "exit_reason": "target", "side": "buy"})
        history[signal_id] = {
            "details": {
                "confidence": 80.0,
                "symbol": "BTC/USDT",
                "timeframe": "1h",
                "candle_time": stamp,
            }
        }
        if index < 6:
            feature_hash, features, values = hash_a, ["f1"], {"f1": 1.0}
        else:
            feature_hash, features, values = hash_b, ["f1", "f2"], {"f1": 2.0, "f2": 3.0}
        connection.execute(
            "INSERT INTO feature_vectors(symbol, timeframe, candle_time_utc, feature_set_hash, "
            "feature_list_json, values_json, recorded_at_utc) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                "BTC/USDT",
                "1h",
                stamp,
                feature_hash,
                json.dumps(features),
                json.dumps(values),
                stamp,
            ),
        )
    connection.commit()
    connection.close()
    _FakeLedger.resolutions = resolutions

    class _FakeConfig:
        def get(self, key, default=None):
            if key == "feature_store_path":
                return str(store_path)
            return default

    monkeypatch.setattr(module, "PaperLedger", _FakeLedger)
    monkeypatch.setattr(module, "ConfigManager", _FakeConfig)
    monkeypatch.setattr(module, "SignalTracker", lambda: _FakeTracker(history))

    rows, counts = await module.collect_rows(min_samples=3)
    assert counts == {"BTC/USDT|1h": 9}
    assert len(rows) == 6
    assert all(set(row.values) == {"f1"} for row in rows)
