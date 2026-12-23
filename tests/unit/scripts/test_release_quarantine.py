import json

import pandas as pd

from modeling.artifacts import ArtifactRegistry, build_metadata
from scripts.release_quarantine import main

SYMBOL = "BTC/USDT"
TIMEFRAME = "1h"
KEY = f"xgboost:{SYMBOL}:{TIMEFRAME}"


def _registry(tmp_path):
    registry = ArtifactRegistry(tmp_path / "artifacts")
    source = tmp_path / "model.json"
    source.write_text('{"tree": 1}', encoding="utf-8")
    frame = pd.DataFrame(
        {"close": [1.0, 2.0, 3.0]},
        index=pd.date_range("2024-01-01", periods=3, tz="UTC"),
    )
    metadata = build_metadata(
        frame, ["close"], {"max_depth": 5}, {"rmse": 1.0}, source_files=[source]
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
    return registry


def _write_quarantine(tmp_path, payload):
    path = tmp_path / "runs" / "quarantine.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _args(tmp_path, version="v2"):
    return [
        "--model-type",
        "xgboost",
        "--symbol",
        SYMBOL,
        "--timeframe",
        TIMEFRAME,
        "--version",
        version,
        "--artifact-root",
        str(tmp_path / "artifacts"),
    ]


def test_release_promotes_verified_version_and_removes_only_that_key(tmp_path):
    registry = _registry(tmp_path)
    _write_quarantine(tmp_path, {"keys": [KEY, "lstm:ETH/USDT:1h"]})

    code = main(_args(tmp_path))

    assert code == 0
    assert registry.current_version("xgboost", SYMBOL, TIMEFRAME) == "v2"
    remaining = json.loads((tmp_path / "runs" / "quarantine.json").read_text(encoding="utf-8"))
    assert remaining == {"keys": ["lstm:ETH/USDT:1h"]}


def test_release_tampered_file_changes_nothing(tmp_path):
    registry = _registry(tmp_path)
    quarantine_path = _write_quarantine(tmp_path, {"keys": [KEY]})
    version_dir = registry.version_dir("xgboost", SYMBOL, TIMEFRAME, "v2")
    (version_dir / "model.json").write_text('{"tree": 999}', encoding="utf-8")
    pointer = registry.model_dir("xgboost", SYMBOL, TIMEFRAME) / "current.json"
    before_pointer = pointer.read_bytes()
    before_quarantine = quarantine_path.read_bytes()

    code = main(_args(tmp_path))

    assert code != 0
    assert pointer.read_bytes() == before_pointer
    assert quarantine_path.read_bytes() == before_quarantine


def test_release_missing_version_changes_nothing(tmp_path):
    registry = _registry(tmp_path)
    quarantine_path = _write_quarantine(tmp_path, {"keys": [KEY]})
    pointer = registry.model_dir("xgboost", SYMBOL, TIMEFRAME) / "current.json"
    before_pointer = pointer.read_bytes()
    before_quarantine = quarantine_path.read_bytes()

    code = main(_args(tmp_path, version="v9"))

    assert code != 0
    assert pointer.read_bytes() == before_pointer
    assert quarantine_path.read_bytes() == before_quarantine


def test_release_unreadable_quarantine_changes_nothing(tmp_path):
    registry = _registry(tmp_path)
    quarantine_path = _write_quarantine(tmp_path, "{not json")
    pointer = registry.model_dir("xgboost", SYMBOL, TIMEFRAME) / "current.json"
    before_pointer = pointer.read_bytes()
    before_quarantine = quarantine_path.read_bytes()

    code = main(_args(tmp_path))

    assert code != 0
    assert pointer.read_bytes() == before_pointer
    assert quarantine_path.read_bytes() == before_quarantine


def test_release_key_not_quarantined_changes_nothing(tmp_path):
    registry = _registry(tmp_path)
    quarantine_path = _write_quarantine(tmp_path, {"keys": ["lstm:ETH/USDT:1h"]})
    pointer = registry.model_dir("xgboost", SYMBOL, TIMEFRAME) / "current.json"
    before_pointer = pointer.read_bytes()
    before_quarantine = quarantine_path.read_bytes()

    code = main(_args(tmp_path))

    assert code != 0
    assert pointer.read_bytes() == before_pointer
    assert quarantine_path.read_bytes() == before_quarantine
