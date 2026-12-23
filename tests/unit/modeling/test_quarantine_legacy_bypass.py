import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from modeling.artifacts import ArtifactRegistry, build_metadata
from modeling.model_manager import ModelManager

SYMBOL = "BTC/USDT"
TIMEFRAME = "1h"
MODEL_TYPES = ("lstm", "xgboost")


class _FakeFeatureEngineer:
    def __init__(self):
        self.scaler = SimpleNamespace(scale_=np.array([1.0]))

    def create_features(self, data):
        return pd.DataFrame(
            {
                "close": data["close"].to_numpy(dtype=float),
                "volume": data["volume"].to_numpy(dtype=float),
            },
            index=data.index,
        )

    def get_typical_volatility(self, timeframe):
        return 0.01


class _FakeModel:
    instances = []

    def __init__(self, symbol, timeframe, model_path, config_manager=None):
        type(self).instances.append(self)
        self.symbol = symbol
        self.timeframe = timeframe
        self.model_path = Path(model_path)
        self.is_trained = False
        self._is_closed = False
        self.load_called = False
        self.fit_warm_start = None
        self.params = {"max_depth": 5}
        self.feature_engineer = _FakeFeatureEngineer()
        self.calibrator = SimpleNamespace(calibration_data={})

    def _get_model_paths(self, model_name, extension):
        safe = self.symbol.lower().replace("/", "")
        suffix = f"{safe}_{self.timeframe}"
        return (
            self.model_path / f"{model_name}_{suffix}.{extension}",
            self.model_path / f"scaler_{model_name}_{suffix}.json",
        )

    def load(self):
        self.load_called = True
        self.is_trained = True

    def fit(self, data, warm_start=False, **kwargs):
        self.fit_warm_start = warm_start
        model_type = self.model_path.name
        if model_type not in MODEL_TYPES:
            model_type = "xgboost"
        extension = "keras" if model_type == "lstm" else "json"
        model_file, scaler_file = self._get_model_paths(model_type, extension)
        model_file.parent.mkdir(parents=True, exist_ok=True)
        model_file.write_text("{}", encoding="utf-8")
        scaler_file.write_text("{}", encoding="utf-8")
        self.is_trained = True
        return True

    def predict(self, data):
        close = float(data["close"].iloc[-1])
        return np.array([close * 1.01]), 0.1

    def cleanup(self):
        self._is_closed = True


class _Provider:
    async def get_data_for_model(self, symbol, timeframe, for_prediction=False):
        return _frame()


def _frame(rows=120):
    index = pd.date_range("2024-01-01", periods=rows, freq="1h", tz="UTC")
    close = np.linspace(100.0, 130.0, rows)
    return pd.DataFrame(
        {
            "open": close,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": np.full(rows, 1000.0),
        },
        index=index,
    )


def _manager(tmp_path):
    manager = ModelManager(data_provider=_Provider(), model_path=str(tmp_path / "models"))
    manager.artifacts = ArtifactRegistry(tmp_path / "artifacts")
    manager._get_model_class = lambda model_type: _FakeModel
    return manager


def _legacy_files(tmp_path, model_type):
    extension = "keras" if model_type == "lstm" else "json"
    directory = tmp_path / "models" / model_type
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{model_type}_btcusdt_{TIMEFRAME}.{extension}").write_text(
        "legacy", encoding="utf-8"
    )
    (directory / f"scaler_{model_type}_btcusdt_{TIMEFRAME}.json").write_text("{}", encoding="utf-8")


def _registry_version(tmp_path, model_type, update_current=True):
    registry = ArtifactRegistry(tmp_path / "artifacts")
    source = tmp_path / f"source-{model_type}.bin"
    source.write_text("artifact", encoding="utf-8")
    frame = pd.DataFrame(
        {"close": [1.0, 2.0, 3.0]},
        index=pd.date_range("2024-01-01", periods=3, tz="UTC"),
    )
    metadata = build_metadata(
        frame, ["close"], {"max_depth": 5}, {"rmse": 1.0}, source_files=[source]
    )
    registry.create_version(
        model_type,
        SYMBOL,
        TIMEFRAME,
        [source],
        metadata=metadata,
        version="v1",
        update_current=update_current,
    )
    return registry


def _write_quarantine(tmp_path, payload):
    path = tmp_path / "runs" / "quarantine.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.parametrize("model_type", MODEL_TYPES)
async def test_quarantined_key_never_loads_legacy_model(tmp_path, model_type):
    _registry_version(tmp_path, model_type)
    _legacy_files(tmp_path, model_type)
    _write_quarantine(tmp_path, {"keys": [f"{model_type}:{SYMBOL}:{TIMEFRAME}"]})
    manager = _manager(tmp_path)

    model = await manager.get_model(model_type, SYMBOL, TIMEFRAME)

    assert model is not None
    assert model.is_trained is False
    assert model.load_called is False
    await manager.shutdown()


@pytest.mark.parametrize("model_type", MODEL_TYPES)
async def test_unreadable_quarantine_never_loads_legacy_model(tmp_path, model_type):
    _legacy_files(tmp_path, model_type)
    _write_quarantine(tmp_path, "{not json")
    manager = _manager(tmp_path)

    model = await manager.get_model(model_type, SYMBOL, TIMEFRAME)

    assert model is not None
    assert model.is_trained is False
    assert model.load_called is False
    await manager.shutdown()


@pytest.mark.parametrize("model_type", MODEL_TYPES)
async def test_versions_without_pointer_never_load_legacy_model(tmp_path, model_type):
    _registry_version(tmp_path, model_type, update_current=False)
    _legacy_files(tmp_path, model_type)
    manager = _manager(tmp_path)

    model = await manager.get_model(model_type, SYMBOL, TIMEFRAME)

    assert model is not None
    assert model.is_trained is False
    assert model.load_called is False
    await manager.shutdown()


@pytest.mark.parametrize("model_type", MODEL_TYPES)
async def test_legacy_model_loads_only_without_registry_version_or_quarantine(tmp_path, model_type):
    _legacy_files(tmp_path, model_type)
    manager = _manager(tmp_path)

    model = await manager.get_model(model_type, SYMBOL, TIMEFRAME)

    assert model is not None
    assert model.is_trained is True
    assert model.load_called is True
    await manager.shutdown()


@pytest.mark.parametrize("model_type", MODEL_TYPES)
async def test_cached_model_is_evicted_once_key_is_quarantined(tmp_path, model_type):
    _legacy_files(tmp_path, model_type)
    manager = _manager(tmp_path)
    loaded = await manager.get_model(model_type, SYMBOL, TIMEFRAME)
    assert loaded.is_trained is True

    _write_quarantine(tmp_path, {"keys": [f"{model_type}:{SYMBOL}:{TIMEFRAME}"]})
    model = await manager.get_model(model_type, SYMBOL, TIMEFRAME)

    assert model is not None
    assert model.is_trained is False
    assert model.load_called is False
    await manager.shutdown()


@pytest.mark.parametrize("model_type", MODEL_TYPES)
async def test_warm_start_never_continues_from_quarantined_legacy_model(tmp_path, model_type):
    _FakeModel.instances.clear()
    _legacy_files(tmp_path, model_type)
    _write_quarantine(tmp_path, {"keys": [f"{model_type}:{SYMBOL}:{TIMEFRAME}"]})
    manager = _manager(tmp_path)

    outcome = await manager.train_model(
        model_type, SYMBOL, TIMEFRAME, _frame(), promote=False, warm_start=True
    )

    assert outcome is not None
    fitted = [item for item in _FakeModel.instances if item.fit_warm_start is not None]
    assert fitted
    assert all(item.fit_warm_start is False for item in fitted)
    await manager.shutdown()


def test_is_quarantined_public_api(tmp_path):
    registry = _registry_version(tmp_path, "xgboost")
    assert registry.is_quarantined("xgboost", SYMBOL, TIMEFRAME) is False

    _write_quarantine(tmp_path, {"keys": ["xgboost:BTC/USDT:1h"]})
    assert registry.is_quarantined("xgboost", SYMBOL, TIMEFRAME) is True
    assert registry.is_quarantined("xgboost", "ETH/USDT", TIMEFRAME) is False

    _write_quarantine(tmp_path, "{not json")
    assert registry.is_quarantined("xgboost", SYMBOL, TIMEFRAME) is True
