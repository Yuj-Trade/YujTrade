import pandas as pd
import pytest

from modeling.artifacts import ArtifactRegistry, build_metadata


def _registry_with_version(tmp_path):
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
    registry.create_version(
        "xgboost",
        "BTC/USDT",
        "1h",
        [source],
        metadata=metadata,
        version="v1",
        update_current=False,
    )
    return registry


def test_promote_version_blocked_for_tmp_registry_by_default(tmp_path):
    registry = _registry_with_version(tmp_path)

    with pytest.raises(AssertionError, match="real training path reached from unit test"):
        registry.promote_version("xgboost", "BTC/USDT", "1h", "v1")
