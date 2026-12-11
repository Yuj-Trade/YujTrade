import math

import pytest

from domain.meta_label import (
    Calibrator,
    apply_calibrator,
    brier_score,
    isotonic_calibrate,
    label_from_reason,
    platt_calibrate,
    reliability_bins,
    split_counts,
)


def test_label_from_reason_manual_values():
    assert label_from_reason("target") == 1
    assert label_from_reason("stop") == 0
    assert label_from_reason("expired") is None


def test_split_counts_manual_values():
    assert split_counts(100) == (70, 15, 15)
    assert split_counts(10) == (7, 1, 2)
    assert split_counts(3) == (2, 0, 1)
    assert split_counts(2) == (1, 0, 1)
    assert split_counts(1) == (0, 0, 1)
    assert split_counts(0) == (0, 0, 0)


def test_isotonic_pools_violations_and_clamps_at_ends():
    calibrator = isotonic_calibrate([0.1, 0.2, 0.9], [1, 0, 1])
    assert calibrator.points == ((0.2, 0.5), (0.9, 1.0))
    assert apply_calibrator(calibrator, 0.0) == pytest.approx(0.5)
    assert apply_calibrator(calibrator, 2.0) == pytest.approx(1.0)
    assert apply_calibrator(calibrator, 0.55) == pytest.approx(0.75)
    with pytest.raises(ValueError):
        isotonic_calibrate([0.1, 0.2], [1])


def test_platt_calibrator_is_monotonic_and_bounded():
    calibrator = platt_calibrate([0.0, 0.25, 0.5, 0.75, 1.0], [0, 0, 1, 1, 1], iterations=200)
    low = apply_calibrator(calibrator, 0.0)
    high = apply_calibrator(calibrator, 1.0)
    assert 0.0 <= low < high <= 1.0
    flat = Calibrator(kind="platt", slope=0.0, intercept=0.0)
    assert apply_calibrator(flat, 0.37) == pytest.approx(0.5)
    with pytest.raises(ValueError):
        platt_calibrate([0.1], [0, 1])
    with pytest.raises(ValueError):
        apply_calibrator(flat, math.inf)


def test_brier_score_manual_value_and_boundaries():
    assert brier_score([0.0, 0.5, 1.0], [0, 0, 1]) == pytest.approx(0.25 / 3)
    assert brier_score([], []) == 0.0
    assert brier_score([0.25], [0]) == pytest.approx(0.0625)
    with pytest.raises(ValueError):
        brier_score([0.5], [0, 1])
    with pytest.raises(ValueError):
        brier_score([math.nan], [0])


def test_reliability_bins_manual_counts_and_clamping():
    bins = reliability_bins([0.05, 0.15, 0.95, 1.2], [0, 1, 1, 0], n_bins=10)
    assert [item.index for item in bins] == [0, 1, 9]
    assert bins[0].count == 1 and bins[0].mean_prediction == pytest.approx(0.05)
    assert bins[0].observed_rate == pytest.approx(0.0)
    assert bins[1].observed_rate == pytest.approx(1.0)
    assert bins[2].count == 2
    assert bins[2].mean_prediction == pytest.approx((0.95 + 1.0) / 2)
    assert bins[2].observed_rate == pytest.approx(0.5)
    with pytest.raises(ValueError):
        reliability_bins([0.5, 0.5], [1], n_bins=10)
