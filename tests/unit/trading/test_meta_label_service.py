import os
import sqlite3
from datetime import UTC, datetime
from types import SimpleNamespace

import trading.meta_label_service as meta_module
from common.artifact_cache import ArtifactCache
from domain.meta_label import Calibrator
from features.feature_store import _SCHEMA as FEATURE_STORE_SCHEMA
from features.feature_store import canonical_feature_set_hash
from modeling.meta_model import MetaLabelFit, MetaLabelModel
from trading.meta_label_service import MetaLabelService


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _FakeRegistry:
    def __init__(self, directory):
        self.directory = directory

    def current_dir(self, *args):
        return self.directory


def test_model_for_reloads_after_refresh_and_mtime_change(tmp_path, monkeypatch):
    now = [7000.0]
    service = MetaLabelService(
        _Config({"meta_label_mode": "enforce", "artifact_refresh_seconds": 300}),
        feature_store_path=tmp_path / "feature_store.db",
    )
    service._artifact_cache = ArtifactCache(refresh_seconds=300, clock=lambda: now[0])
    registry = _FakeRegistry(None)
    service.registry = registry
    calls = []

    def fake_load(directory):
        calls.append(directory)
        return SimpleNamespace(fit=SimpleNamespace())

    monkeypatch.setattr(meta_module, "load_model", fake_load)
    assert service.model_for("BTC/USDT", "1h") is None
    registry.directory = tmp_path
    assert service.model_for("BTC/USDT", "1h") is None
    assert calls == []
    now[0] += 300
    first = service.model_for("BTC/USDT", "1h")
    assert first is not None
    assert service.model_for("BTC/USDT", "1h") is first
    assert len(calls) == 1
    os.utime(tmp_path, (1000.0, 1000.0))
    assert service.model_for("BTC/USDT", "1h") is not first
    assert len(calls) == 2


def test_cached_probability_not_served_when_model_unavailable(tmp_path):
    service = MetaLabelService(
        _Config({"meta_label_mode": "enforce"}),
        feature_store_path=tmp_path / "feature_store.db",
    )
    service.registry = _FakeRegistry(None)
    signal = SimpleNamespace(
        symbol="BTC/USDT",
        timeframe="1h",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
    )
    service._cache[service._stamp(signal.symbol, signal.timeframe, signal.timestamp)] = 0.7

    assert service.probability(signal) is None


class _CapturingBooster:
    def __init__(self):
        self.frame = None

    def predict_proba(self, frame):
        self.frame = frame
        return [[0.25, 0.75]]


async def test_probability_cache_evicts_oldest_beyond_limit(tmp_path, monkeypatch):
    from datetime import timedelta

    service = MetaLabelService(
        _Config({"meta_label_mode": "enforce"}),
        feature_store_path=tmp_path / "feature_store.db",
    )
    fake_model = SimpleNamespace(
        feature_list=("f1",),
        fit=SimpleNamespace(store_feature_set_hash="hash-b"),
        probability=lambda feature_list, values: 0.7,
    )
    monkeypatch.setattr(service, "model_for", lambda symbol, timeframe: fake_model)

    async def fake_vector(symbol, timeframe, candle_time, store_hash=""):
        return {"f1": 1.0}

    monkeypatch.setattr(service, "_stored_vector", fake_vector)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    signals = [
        SimpleNamespace(
            symbol="BTC/USDT",
            timeframe="1h",
            timestamp=base + timedelta(minutes=index),
            confidence_score=80.0,
            signal_type=SimpleNamespace(value="buy"),
        )
        for index in range(5001)
    ]
    for signal in signals:
        await service.probability_for(signal)
    assert len(service._cache) == 5000
    assert service.cached_probability("BTC/USDT", "1h", signals[0].timestamp) is None
    assert service.cached_probability("BTC/USDT", "1h", signals[-1].timestamp) == 0.7


async def test_probability_for_uses_only_the_store_hash_vector(tmp_path, monkeypatch):
    store_path = tmp_path / "feature_store.db"
    connection = sqlite3.connect(store_path)
    connection.executescript(FEATURE_STORE_SCHEMA)
    stamp_time = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    stamp = stamp_time.strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")
    hash_a = canonical_feature_set_hash(["f1"])
    hash_b = canonical_feature_set_hash(["f1", "f2"])
    for feature_hash, features, values in [
        (hash_a, ["f1"], {"f1": 1.0}),
        (hash_b, ["f1", "f2"], {"f1": 2.0, "f2": 3.0}),
    ]:
        connection.execute(
            "INSERT INTO feature_vectors(symbol, timeframe, candle_time_utc, feature_set_hash, "
            "feature_list_json, values_json, recorded_at_utc) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                "BTC/USDT",
                "1h",
                stamp,
                feature_hash,
                __import__("json").dumps(features),
                __import__("json").dumps(values),
                stamp,
            ),
        )
    connection.commit()
    connection.close()

    service = MetaLabelService(
        _Config({"meta_label_mode": "enforce"}), feature_store_path=store_path
    )
    feature_list = ("f1", "f2", "__confidence", "__direction", "__timeframe")
    fit = MetaLabelFit(
        symbol="BTC/USDT",
        timeframe="1h",
        feature_list=feature_list,
        train_window=("2026-01-01", "2026-01-02"),
        train_count=1,
        calibration_count=1,
        evaluation_count=1,
        calibration_method="platt",
        brier=0.25,
        feature_set_hash=canonical_feature_set_hash(list(feature_list)),
        bins=(),
        positive_rate=0.5,
    )
    object.__setattr__(fit, "store_feature_set_hash", hash_b)
    booster = _CapturingBooster()
    model = MetaLabelModel(
        booster, Calibrator(kind="platt", slope=0.0, intercept=0.0), feature_list, fit
    )
    monkeypatch.setattr(service, "model_for", lambda symbol, timeframe: model)
    signal = SimpleNamespace(
        symbol="BTC/USDT",
        timeframe="1h",
        timestamp=stamp_time,
        confidence_score=80.0,
        signal_type=SimpleNamespace(value="buy"),
    )
    probability = await service.probability_for(signal)
    assert probability is not None
    assert booster.frame[0][0] == 2.0
    assert booster.frame[0][1] == 3.0
