import json

import pytest

from domain.meta_label import Calibrator, MetaLabelRow
from features.feature_store import canonical_feature_set_hash
from modeling.meta_model import MetaLabelFit, MetaLabelModel, build_model, load_model


class _StubBooster:
    def predict_proba(self, frame):
        self.frame = frame
        return [[0.25, 0.75]]


def _fit(feature_list=("f1", "f2")):
    return MetaLabelFit(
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


def test_raw_probability_raises_for_missing_feature():
    model = MetaLabelModel(_StubBooster(), Calibrator(kind="platt"), ("f1", "f2"), _fit())
    with pytest.raises(ValueError, match="f2"):
        model.raw_probability(("f1", "f2"), {"f1": 1.0})


def test_build_model_store_hash_covers_base_features_only():
    rows = []
    for index in range(10):
        rows.append(
            MetaLabelRow(
                symbol="BTC/USDT",
                timeframe="1h",
                candle_time=f"2026-01-{(index + 1):02d}T00:00:00+00:00",
                confidence=50.0 + index,
                direction="buy" if index % 2 else "sell",
                label=index % 2,
                values={"a": float(index), "b": float(index % 3)},
            )
        )
    _model, fit = build_model(rows)
    assert fit.store_feature_set_hash == canonical_feature_set_hash(["a", "b"])
    assert fit.feature_set_hash != fit.store_feature_set_hash


def test_load_model_rejects_artifact_without_store_hash(tmp_path):
    payload = {
        "symbol": "BTC/USDT",
        "timeframe": "1h",
        "feature_list": ["f1"],
        "feature_set_hash": "abc",
        "calibrator": {"kind": "platt", "points": [], "slope": 1.0, "intercept": 0.0},
    }
    (tmp_path / "meta_label.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "meta_label.ubj").write_bytes(b"")
    with pytest.raises(ValueError, match="retrain"):
        load_model(tmp_path)


def test_load_model_rejects_empty_store_hash(tmp_path):
    payload = {
        "symbol": "BTC/USDT",
        "timeframe": "1h",
        "feature_list": ["f1"],
        "feature_set_hash": "abc",
        "store_feature_set_hash": "",
        "calibrator": {"kind": "platt", "points": [], "slope": 1.0, "intercept": 0.0},
    }
    (tmp_path / "meta_label.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "meta_label.ubj").write_bytes(b"")
    with pytest.raises(ValueError, match="retrain"):
        load_model(tmp_path)
