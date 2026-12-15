"""Walk-forward folds, purge/embargo separation and the holdout guard.

Regression net for the no-leakage contract: the objective and any
validation logic must never observe test or holdout rows.
"""

import importlib.util
import statistics
from pathlib import Path

import pandas as pd
import pytest

from backtesting.walk_forward import (
    HoldoutGuard,
    WalkForwardValidator,
    cpcv_median_path_index,
    cpcv_report,
)
from domain.validation_stats import deflated_sharpe, expected_max_sharpe, kurtosis, sharpe, skewness
from modeling.optimization import purged_objective_score

ROOT = Path(__file__).resolve().parents[3]


def _load_run_holdout():
    spec = importlib.util.spec_from_file_location(
        "run_holdout_under_test", ROOT / "scripts" / "run_holdout.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ohlcv_csv(path: Path, rows: int = 120) -> Path:
    index = pd.date_range("2024-01-01", periods=rows, freq="1h")
    frame = pd.DataFrame(
        {
            "open": [100.0 + i for i in range(rows)],
            "high": [101.0 + i for i in range(rows)],
            "low": [99.0 + i for i in range(rows)],
            "close": [100.5 + i for i in range(rows)],
            "volume": [1000.0] * rows,
        },
        index=index,
    )
    path.write_text(frame.to_csv(), encoding="utf-8")
    return path


class TestFoldBoundaries:
    def test_five_expanding_folds_with_min_train_fraction(self):
        data = list(range(100))
        folds = WalkForwardValidator(folds=5, min_train_fraction=0.6).split(data)
        assert len(folds) == 5
        assert [f.index for f in folds] == [0, 1, 2, 3, 4]
        boundaries = [60, 68, 76, 84, 92]
        for fold, boundary in zip(folds, boundaries, strict=False):
            assert list(fold.train) == list(range(boundary - 1))
            assert len(fold.train) >= 59
        trains = [len(f.train) for f in folds]
        assert trains == sorted(trains)

    def test_test_windows_are_disjoint(self):
        data = list(range(200))
        folds = WalkForwardValidator(folds=4, min_train_fraction=0.5).split(data)
        seen: set[int] = set()
        for fold in folds:
            window = set(fold.test)
            assert seen.isdisjoint(window)
            seen |= window
        assert len(seen) == sum(len(fold.test) for fold in folds)

    def test_invalid_configuration_rejected(self):
        with pytest.raises(ValueError):
            WalkForwardValidator(folds=0).split(list(range(100)))
        with pytest.raises(ValueError):
            WalkForwardValidator(folds=50, min_train_fraction=0.6).split(list(range(100)))


class TestPurgeAndEmbargo:
    @pytest.mark.parametrize("warmup,sequence", [(5, 10), (10, 3), (0, 7)])
    def test_no_shared_indices_and_gap_covers_embargo(self, warmup, sequence):
        embargo = max(warmup, sequence)
        data = list(range(200))
        folds = WalkForwardValidator(
            folds=5,
            min_train_fraction=0.6,
            warmup_bars=warmup,
            sequence_length=sequence,
        ).split(data)
        assert len(folds) == 5
        for fold in folds:
            train_set = set(fold.train)
            test_list = list(fold.test)
            assert train_set.isdisjoint(test_list)
            gap = min(test_list) - max(train_set)
            assert gap >= embargo

    def test_label_horizon_purges_train_tail(self):
        data = list(range(100))
        folds = WalkForwardValidator(folds=5, min_train_fraction=0.6).split(data)
        assert list(folds[0].train)[-1] == 58
        assert list(folds[0].test)[0] == 60


class TestObjective:
    def test_median_minus_half_std(self):
        sharpes = [1.0, 2.0, 3.0]
        expected = statistics.median(sharpes) - 0.5 * statistics.pstdev(sharpes)
        assert purged_objective_score(sharpes) == pytest.approx(expected)

    def test_empty_scores_rejected(self):
        assert purged_objective_score([]) == -1.0

    def test_single_score_has_zero_spread(self):
        assert purged_objective_score([1.5]) == pytest.approx(1.5)


class TestHoldoutGuard:
    def _guard(self, tmp_path, **kwargs):
        data = list(range(100))
        return HoldoutGuard(data, holdout_fraction=0.15, state_path=tmp_path, **kwargs)

    def test_holdout_split_ratio(self, tmp_path):
        guard = self._guard(tmp_path / "state.json")
        assert len(guard.development) == 85
        assert len(guard.holdout) == 15
        assert set(guard.development).isdisjoint(guard.holdout)

    def test_consume_requires_confirmation(self, tmp_path):
        guard = self._guard(tmp_path / "state.json")
        with pytest.raises(PermissionError):
            guard.consume(confirm=False)

    def test_second_consume_without_force_rejected(self, tmp_path):
        state = tmp_path / "state.json"
        first = self._guard(state)
        assert list(first.consume(confirm=True)) == list(range(85, 100))
        second = self._guard(state)
        with pytest.raises(RuntimeError):
            second.consume(confirm=True)

    def test_force_rerun_allowed_and_recorded(self, tmp_path):
        state = tmp_path / "state.json"
        self._guard(state).consume(confirm=True)
        rerun = self._guard(state).consume(confirm=True, force_rerun=True)
        assert list(rerun) == list(range(85, 100))

    def test_invalid_fraction_rejected(self, tmp_path):
        with pytest.raises(ValueError):
            HoldoutGuard(list(range(10)), holdout_fraction=0.0)


class TestNoLeakage:
    def test_test_rows_never_visible_in_any_train(self):
        data = list(range(300))
        folds = WalkForwardValidator(
            folds=5, min_train_fraction=0.6, warmup_bars=4, sequence_length=9
        ).split(data)
        for fold in folds:
            assert set(fold.train).isdisjoint(fold.test)
        all_test = {row for fold in folds for row in fold.test}
        assert all_test
        for fold in folds:
            assert max(fold.train) + 9 <= min(fold.test)

    def test_holdout_rows_never_in_development(self, tmp_path):
        guard = self._guard(tmp_path / "state.json")
        assert set(guard.development).isdisjoint(guard.holdout)

    def _guard(self, state_path):
        return HoldoutGuard(list(range(100)), holdout_fraction=0.15, state_path=state_path)


class TestRunHoldoutScript:
    def test_run_holdout_guards(self, tmp_path):
        module = _load_run_holdout()
        csv = _ohlcv_csv(tmp_path / "ohlcv.csv")
        state = tmp_path / "holdout_used.json"
        out = tmp_path / "holdout_report.json"
        with pytest.raises(PermissionError):
            module.run_holdout(csv, state, confirm=False, out=out)
        result = module.run_holdout(csv, state, confirm=True, out=out)
        assert result["rows"] == 18
        assert result["data_hash"]
        assert result["config_hash"]
        assert result["start"] < result["end"]
        with pytest.raises(RuntimeError):
            module.run_holdout(csv, state, confirm=True, out=out)
        forced = module.run_holdout(csv, state, confirm=True, force_rerun=True, out=out)
        assert forced["forced"] is True
        assert forced["rows"] == 18


def test_cpcv_report_without_benchmark_has_no_deflated_sharpe():
    report = cpcv_report([[0.01, 0.02, -0.01, 0.03], [0.0, 0.01, 0.0, 0.02]])
    assert report["paths"] == 2
    assert report["deflated_sharpe"] is None
    sharpes = [sharpe([0.01, 0.02, -0.01, 0.03]), sharpe([0.0, 0.01, 0.0, 0.02])]
    assert report["median_path_sharpe"] == pytest.approx(min(sharpes))
    assert report["best_path_sharpe"] == pytest.approx(max(sharpes))
    assert report["worst_path_sharpe"] == pytest.approx(min(sharpes))


def _series_with_sharpe(target):
    import math

    offset = 1.0 / math.sqrt(2.0)
    return [target + offset, target - offset]


@pytest.mark.parametrize(
    ("sharpes", "expected_index", "expected_value"),
    [
        ([0.1, 0.4, 0.2, 0.9], 2, 0.2),
        ([0.1, 0.2, 0.4, 0.9], 1, 0.2),
        ([0.2, 0.2, 0.5, 0.9], 0, 0.2),
        ([0.3, -0.2, 0.8, 0.1, 0.5], 0, 0.3),
    ],
)
def test_cpcv_median_path_index_is_lower_median(sharpes, expected_index, expected_value):
    index = cpcv_median_path_index(sharpes)
    assert index == expected_index
    assert sharpes[index] == pytest.approx(expected_value)
    assert sharpe(_series_with_sharpe(expected_value)) == pytest.approx(expected_value)


@pytest.mark.parametrize(
    ("sharpes", "expected_value"),
    [
        ([0.1, 0.4, 0.2, 0.9], 0.2),
        ([0.1, 0.2, 0.4, 0.9], 0.2),
        ([0.2, 0.2, 0.5, 0.9], 0.2),
        ([0.3, -0.2, 0.8, 0.1, 0.5], 0.3),
    ],
)
def test_cpcv_report_median_path_sharpe_is_lower_median(sharpes, expected_value):
    report = cpcv_report([_series_with_sharpe(value) for value in sharpes])
    assert report["median_path_sharpe"] == pytest.approx(expected_value)


def test_cpcv_median_path_index_rejects_empty():
    with pytest.raises(ValueError):
        cpcv_median_path_index([])


def test_cpcv_report_with_benchmark_inputs_uses_trial_benchmark():
    paths = [[0.01, 0.02, -0.01, 0.03], [0.0, 0.01, 0.0, 0.02], [0.02, 0.02, 0.01, 0.01]]
    trial_sharpes = [0.5, 1.0, 1.5, 0.8]
    report = cpcv_report(paths, benchmark_inputs=(4, trial_sharpes))
    mean = sum(trial_sharpes) / len(trial_sharpes)
    variance = sum((value - mean) ** 2 for value in trial_sharpes) / (len(trial_sharpes) - 1)
    benchmark = expected_max_sharpe(4, variance)
    longest = max(paths, key=len)
    expected = deflated_sharpe(
        report["median_path_sharpe"],
        len(longest),
        skewness(longest),
        kurtosis(longest),
        benchmark,
    )
    assert report["deflated_sharpe"] == pytest.approx(expected)
