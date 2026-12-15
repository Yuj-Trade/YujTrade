import json

import pandas as pd

from config.logger import logger
from modeling.artifacts import ArtifactRegistry, build_metadata


def _registry(tmp_path):
    registry = ArtifactRegistry(tmp_path / "artifacts")
    source = tmp_path / "model.json"
    source.write_text('{"tree": 1}', encoding="utf-8")
    frame = pd.DataFrame(
        {"close": [1.0, 2.0, 3.0]},
        index=pd.date_range("2024-01-01", periods=3, tz="UTC"),
    )
    metadata = build_metadata(
        frame,
        ["close"],
        {"max_depth": 5},
        {"rmse": 10.0, "directional_accuracy": 0.6},
        source_files=[source],
    )
    registry.create_version("xgboost", "BTC/USDT", "1h", [source], metadata=metadata, version="v1")
    return registry


def _write_quarantine(tmp_path, payload):
    path = tmp_path / "runs" / "quarantine.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")


def test_quarantine_absent_file_has_no_effect(tmp_path):
    registry = _registry(tmp_path)

    assert registry.current_version("xgboost", "BTC/USDT", "1h") == "v1"
    assert registry.current_dir("xgboost", "BTC/USDT", "1h") is not None


def test_quarantine_listed_key_is_treated_as_missing(tmp_path):
    registry = _registry(tmp_path)
    _write_quarantine(tmp_path, {"keys": ["xgboost:BTC/USDT:1h"]})

    assert registry.current_version("xgboost", "BTC/USDT", "1h") is None
    assert registry.current_dir("xgboost", "BTC/USDT", "1h") is None
    assert registry.verify_current("xgboost", "BTC/USDT", "1h") is None


def test_quarantine_unlisted_key_still_resolves(tmp_path):
    registry = _registry(tmp_path)
    _write_quarantine(tmp_path, {"keys": ["xgboost:ETH/USDT:1h"]})

    assert registry.current_version("xgboost", "BTC/USDT", "1h") == "v1"


def test_quarantine_malformed_file_fails_closed(tmp_path):
    registry = _registry(tmp_path)
    _write_quarantine(tmp_path, "{not json")
    records = []
    handler_id = logger.add(lambda m: records.append(str(m)), level="CRITICAL")
    try:
        version = registry.current_version("xgboost", "BTC/USDT", "1h")
    finally:
        logger.remove(handler_id)

    assert version is None
    assert any("quarantine" in record.lower() for record in records)
