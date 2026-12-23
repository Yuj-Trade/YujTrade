import asyncio
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from modeling.optimization import purged_objective_score
from scripts.run_trial_study import (
    TrialOutcome,
    _build_default_objective,
    _default_objective_factory,
    _load_stored_candles,
    main,
)


def _fake_factory():
    def objective(index):
        return TrialOutcome(
            params={"x": index},
            sharpe=1.0 + index,
            n_obs=3,
            returns=[0.1, 0.2, 0.3],
            objective=1.0 + index,
            series_kind="walk_forward_oos",
        )

    return objective


def test_two_trials_leave_two_rows_with_study_id(tmp_path):
    registry = tmp_path / "trials.db"

    code = main(
        [
            "--study",
            "demo-study",
            "--trials",
            "2",
            "--registry",
            str(registry),
        ],
        objective_factory=_fake_factory,
    )

    assert code == 0
    from backtesting.trial_registry import TrialRegistry

    rows = asyncio.run(TrialRegistry(registry).trials("demo-study"))
    assert [row["trial_id"] for row in rows] == ["0", "1"]
    assert all(row["series_kind"] == "walk_forward_oos" for row in rows)


def test_invalid_study_id_exits_2(tmp_path):
    with pytest.raises(SystemExit) as exc_info:
        main(
            ["--study", "bad study!", "--registry", str(tmp_path / "t.db")],
            objective_factory=_fake_factory,
        )
    assert exc_info.value.code == 2


def test_missing_objective_exits_2_without_writing(tmp_path):
    registry = tmp_path / "trials.db"

    code = main(
        ["--study", "demo", "--registry", str(registry)],
        objective_factory=lambda: None,
    )

    assert code == 2
    assert not registry.exists()


def _candles(rows=240):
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


def _write_store(path, rows=240):
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE candles (symbol TEXT, timeframe TEXT, ts INTEGER, "
        "open REAL, high REAL, low REAL, close REAL, volume REAL, "
        "PRIMARY KEY (symbol, timeframe, ts))"
    )
    frame = _candles(rows)
    connection.executemany(
        "INSERT INTO candles VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                "BTC/USDT",
                "1h",
                int(ts.timestamp()),
                float(row.open),
                float(row.high),
                float(row.low),
                float(row.close),
                float(row.volume),
            )
            for ts, row in zip(frame.index, frame.itertuples(), strict=True)
        ],
    )
    connection.commit()
    connection.close()
    return frame


class _FakeOptimizer:
    folds = 2

    def _define_xgboost_search_space(self, trial):
        return {
            "n_estimators": trial.suggest_int("n_estimators", 50, 500, step=50),
            "max_depth": trial.suggest_int("max_depth", 3, 10),
        }

    def _define_lstm_search_space(self, trial):
        return {
            "units": trial.suggest_int("units", 32, 256, step=32),
            "lr": trial.suggest_float("lr", 1e-5, 1e-2, log=True),
            "sequence_length": trial.suggest_int("sequence_length", 20, 120, step=10),
        }


class _FakeFitModel:
    instances = []

    def __init__(self, symbol, timeframe, model_path, **params):
        self.symbol = symbol
        self.timeframe = timeframe
        self.model_path = str(model_path)
        self.params = params
        self.sequence_length = 0
        self.cleaned = False
        type(self).instances.append(self)

    def fit(self, data):
        path = Path(self.model_path)
        path.mkdir(parents=True, exist_ok=True)
        (path / "marker.txt").write_text("fit", encoding="utf-8")
        return True

    def predict(self, data):
        return np.array([[float(data["close"].iloc[-1])]]), 0.0

    def cleanup(self):
        self.cleaned = True


def test_load_stored_candles_reads_local_store_sorted(tmp_path):
    store = tmp_path / "ohlcv.db"
    expected = _write_store(store, rows=240)

    frame = _load_stored_candles(store, "BTC/USDT", "1h", 240)

    assert frame is not None
    assert len(frame) == 240
    assert list(frame.columns) == ["open", "high", "low", "close", "volume"]
    assert frame.index.is_monotonic_increasing
    assert float(frame["close"].iloc[-1]) == float(expected["close"].iloc[-1])


def test_load_stored_candles_missing_store_returns_none(tmp_path):
    assert _load_stored_candles(tmp_path / "missing.db", "BTC/USDT", "1h", 240) is None


def test_default_factory_with_insufficient_data_returns_none(tmp_path):
    frame = _candles(rows=50)

    objective = _default_objective_factory(
        symbol="BTC/USDT",
        timeframe="1h",
        model_type="xgboost",
        artifact_root=tmp_path / "artifacts",
        _data=frame,
        _optimizer=_FakeOptimizer(),
        _model_class=_FakeFitModel,
    )

    assert objective is None


def test_default_objective_uses_optimizer_and_purged_score_in_tmp(tmp_path):
    _FakeFitModel.instances.clear()
    objective = _build_default_objective(
        symbol="BTC/USDT",
        timeframe="1h",
        model_type="xgboost",
        data=_candles(rows=240),
        artifact_root=tmp_path / "artifacts",
        optimizer=_FakeOptimizer(),
        model_class=_FakeFitModel,
    )

    outcome = objective(0)

    assert outcome.series_kind == "walk_forward_oos"
    assert set(outcome.params) == {"n_estimators", "max_depth"}
    assert outcome.n_obs == 96
    assert outcome.objective == pytest.approx(purged_objective_score([outcome.objective]))
    assert np.isfinite(outcome.objective)
    assert outcome.objective != -1.0
    assert outcome.sharpe > 0
    assert _FakeFitModel.instances
    assert all(instance.cleaned for instance in _FakeFitModel.instances)
    assert not list((tmp_path / "artifacts").rglob("current.json"))


def test_default_objective_for_lstm_sets_sequence_length(tmp_path):
    _FakeFitModel.instances.clear()
    objective = _build_default_objective(
        symbol="BTC/USDT",
        timeframe="1h",
        model_type="lstm",
        data=_candles(rows=240),
        artifact_root=tmp_path / "artifacts",
        optimizer=_FakeOptimizer(),
        model_class=_FakeFitModel,
    )

    outcome = objective(1)

    assert "sequence_length" not in outcome.params
    assert all(instance.sequence_length >= 20 for instance in _FakeFitModel.instances)


def test_main_default_insufficient_store_exits_2_and_writes_nothing(tmp_path):
    store = tmp_path / "ohlcv.db"
    _write_store(store, rows=50)
    registry = tmp_path / "trials.db"
    artifact_root = tmp_path / "artifacts"

    code = main(
        [
            "--study",
            "demo",
            "--registry",
            str(registry),
            "--symbol",
            "BTC/USDT",
            "--timeframe",
            "1h",
            "--model-type",
            "xgboost",
            "--ohlcv-store-path",
            str(store),
            "--artifact-root",
            str(artifact_root),
        ]
    )

    assert code == 2
    assert not registry.exists()
    assert not artifact_root.exists()


@pytest.mark.parametrize("trials", ["0", "201"])
def test_trials_bounds_enforced(tmp_path, trials):
    with pytest.raises(SystemExit) as exc_info:
        main(
            [
                "--study",
                "demo",
                "--trials",
                trials,
                "--registry",
                str(tmp_path / "t.db"),
            ],
            objective_factory=_fake_factory,
        )
    assert exc_info.value.code == 2
