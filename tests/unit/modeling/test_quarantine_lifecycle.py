import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from config.logger import logger
from modeling.artifacts import ArtifactRegistry, build_metadata
from modeling.model_manager import ModelManager

SYMBOL = "BTC/USDT"
TIMEFRAME = "1h"


def _frame(rows=3):
    return pd.DataFrame(
        {"close": [1.0, 2.0, 3.0][:rows]},
        index=pd.date_range("2024-01-01", periods=rows, tz="UTC"),
    )


def _write_quarantine(tmp_path, payload):
    path = tmp_path / "runs" / "quarantine.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _registry(tmp_path):
    registry = ArtifactRegistry(tmp_path / "artifacts")
    source = tmp_path / "model.json"
    source.write_text('{"tree": 1}', encoding="utf-8")
    metadata = build_metadata(
        _frame(), ["close"], {"max_depth": 5}, {"rmse": 1.0}, source_files=[source]
    )
    registry.create_version("xgboost", SYMBOL, TIMEFRAME, [source], metadata=metadata, version="v1")
    registry.create_version(
        "xgboost",
        SYMBOL,
        TIMEFRAME,
        [source],
        metadata=metadata,
        version="v2",
        update_current=False,
    )
    return registry, source, metadata


def test_promote_version_raises_for_quarantined_key_and_keeps_pointer(tmp_path):
    registry, _, _ = _registry(tmp_path)
    _write_quarantine(tmp_path, {"keys": ["xgboost:BTC/USDT:1h"]})

    try:
        registry.promote_version("xgboost", SYMBOL, TIMEFRAME, "v2")
        raised = None
    except ValueError as exc:
        raised = exc

    assert raised is not None
    assert "quarantin" in str(raised).lower()
    _write_quarantine(tmp_path, {"keys": []})
    assert registry.current_version("xgboost", SYMBOL, TIMEFRAME) == "v1"


def test_promote_version_raises_when_quarantine_unreadable(tmp_path):
    registry, _, _ = _registry(tmp_path)
    _write_quarantine(tmp_path, "{not json")

    try:
        registry.promote_version("xgboost", SYMBOL, TIMEFRAME, "v2")
        raised = None
    except ValueError as exc:
        raised = exc

    assert raised is not None


def test_create_version_update_current_stores_without_moving_quarantined_pointer(tmp_path):
    registry, source, metadata = _registry(tmp_path)
    _write_quarantine(tmp_path, {"keys": ["xgboost:BTC/USDT:1h"]})
    pointer = registry.model_dir("xgboost", SYMBOL, TIMEFRAME) / "current.json"
    before = pointer.read_bytes()
    records = []
    handler_id = logger.add(lambda message: records.append(str(message)), level="WARNING")
    try:
        directory = registry.create_version(
            "xgboost",
            SYMBOL,
            TIMEFRAME,
            [source],
            metadata=metadata,
            version="v3",
            update_current=True,
        )
    finally:
        logger.remove(handler_id)

    assert directory.name == "v3"
    assert "v3" in registry.list_versions("xgboost", SYMBOL, TIMEFRAME)
    assert pointer.read_bytes() == before
    assert any("quarantin" in record.lower() for record in records)
    _write_quarantine(tmp_path, {"keys": []})
    assert registry.current_version("xgboost", SYMBOL, TIMEFRAME) == "v1"


def test_create_version_update_current_moves_pointer_when_not_quarantined(tmp_path):
    registry, source, metadata = _registry(tmp_path)

    registry.create_version(
        "xgboost",
        SYMBOL,
        TIMEFRAME,
        [source],
        metadata=metadata,
        version="v3",
        update_current=True,
    )

    assert registry.current_version("xgboost", SYMBOL, TIMEFRAME) == "v3"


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
    def __init__(self, model_path):
        self.model_path = Path(model_path)
        self.is_trained = False
        self._is_closed = False
        self.params = {"max_depth": 5}
        self.feature_engineer = _FakeFeatureEngineer()
        self.calibrator = SimpleNamespace(calibration_data={})

    def _get_model_paths(self, model_name, extension):
        safe = SYMBOL.lower().replace("/", "")
        suffix = f"{safe}_{TIMEFRAME}"
        return (
            self.model_path / f"{model_name}_{suffix}.{extension}",
            self.model_path / f"scaler_{model_name}_{suffix}.json",
        )

    def fit(self, data, warm_start=False, **kwargs):
        model_file, scaler_file = self._get_model_paths("xgboost", "json")
        model_file.parent.mkdir(parents=True, exist_ok=True)
        model_file.write_text("{}", encoding="utf-8")
        scaler_file.write_text("{}", encoding="utf-8")
        self.is_trained = True
        return True

    def predict(self, data):
        return np.array([float(data["close"].iloc[-1]) * 1.01]), 0.1

    def cleanup(self):
        self._is_closed = True


class _Provider:
    async def get_data_for_model(self, symbol, timeframe, for_prediction=False):
        return None


def _train_frame(rows=120):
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


async def test_train_model_quarantined_stores_version_without_promoting_or_caching(tmp_path):
    registry, _, _ = _registry(tmp_path)
    _write_quarantine(tmp_path, {"keys": ["xgboost:BTC/USDT:1h"]})
    pointer = registry.model_dir("xgboost", SYMBOL, TIMEFRAME) / "current.json"
    before = pointer.read_bytes()
    model = _FakeModel(tmp_path / "models" / "xgboost")
    manager = ModelManager(data_provider=_Provider(), model_path=str(tmp_path / "models"))
    manager.artifacts = registry
    model.model_path = tmp_path / "models" / "xgboost"

    async def _get_model(model_type, symbol, timeframe, auto_load=True):
        return model

    manager.get_model = _get_model

    outcome = await manager.train_model("xgboost", SYMBOL, TIMEFRAME, _train_frame(), promote=True)

    assert outcome is not None
    assert outcome.promoted is False
    assert pointer.read_bytes() == before
    assert "xgboost-BTC/USDT-1h" not in manager._cache
    await manager.shutdown()
