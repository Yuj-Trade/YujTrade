import numpy as np
import pandas as pd
import pytest

from domain.cpcv import cpcv_splits
from modeling.optimization import HyperparameterOptimizer


class _RecordingModel:
    def __init__(self):
        self.inputs: list[pd.Index] = []

    def predict(self, data):
        self.inputs.append(data.index.copy())
        return np.array([[float(data["close"].iloc[-1])]]), 0.0


def _ohlcv(index, closes):
    closes = np.asarray(closes, dtype=float)
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": np.full(len(closes), 1000.0),
        },
        index=index,
    )


def _middle_test_split():
    splits = cpcv_splits(60, 6, 2, label_horizon=3, embargo_pct=0.01)
    for train_indices, test_indices in splits:
        if test_indices == tuple(range(10, 30)):
            return train_indices, test_indices
    raise AssertionError("middle test block split not found")


def test_cpcv_validation_series_never_feeds_future_rows_to_model():
    data = _ohlcv(range(60), [100.0 + position for position in range(60)])
    train_indices, test_indices = _middle_test_split()
    model = _RecordingModel()
    series = HyperparameterOptimizer._default_validation_series(
        model, data.iloc[list(train_indices)], data.iloc[list(test_indices)]
    )
    assert len(series) == len(test_indices)
    assert len(model.inputs) == len(test_indices)
    for position, test_position in enumerate(test_indices):
        seen = model.inputs[position]
        assert len(seen) > 0
        assert max(seen) <= test_position
        assert list(seen) == sorted(seen)


def test_cpcv_validation_series_never_feeds_future_rows_with_datetime_index():
    index = pd.date_range("2026-01-01", periods=60, freq="D")
    data = _ohlcv(index, [100.0 + position for position in range(60)])
    train_indices, test_indices = _middle_test_split()
    model = _RecordingModel()
    HyperparameterOptimizer._default_validation_series(
        model, data.iloc[list(train_indices)], data.iloc[list(test_indices)]
    )
    for position, test_position in enumerate(test_indices):
        seen = model.inputs[position]
        assert len(seen) > 0
        assert max(seen) <= index[test_position]
        assert list(seen) == sorted(seen)


def test_cpcv_validation_series_block_returns_use_pre_block_close():
    data = _ohlcv(range(30), [100.0 + position for position in range(30)])
    test_positions = list(range(10, 15)) + list(range(20, 25))
    train_positions = [position for position in range(30) if position not in test_positions]
    model = _RecordingModel()
    series = HyperparameterOptimizer._default_validation_series(
        model, data.iloc[train_positions], data.iloc[test_positions]
    )
    assert series[0] == pytest.approx((110.0 - 109.0) / 109.0)
    assert series[5] == pytest.approx((120.0 - 119.0) / 119.0)
    assert series[6] == pytest.approx((121.0 - 120.0) / 120.0)


def test_walk_forward_validation_series_history_is_unchanged():
    data = _ohlcv(range(60), [100.0 + position for position in range(60)])
    model = _RecordingModel()
    series = HyperparameterOptimizer._default_validation_series(
        model, data.iloc[:30], data.iloc[40:50]
    )
    assert series[0] == pytest.approx((140.0 - 129.0) / 129.0)
    assert series[1] == pytest.approx((141.0 - 140.0) / 140.0)
    for offset, seen in enumerate(model.inputs):
        assert list(seen) == list(range(30)) + list(range(40, 41 + offset))
