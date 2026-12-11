import math

import pytest

from domain.validation_stats import (
    deflated_sharpe,
    expected_max_sharpe,
    kurtosis,
    pbo_cscv,
    sharpe,
    skewness,
)


def test_sharpe_manual_value_and_boundaries():
    assert sharpe([0.01, 0.02, 0.03]) == pytest.approx(2.0)
    assert sharpe([0.01]) == 0.0
    assert sharpe([0.01, 0.01, 0.01]) == 0.0
    with pytest.raises(ValueError):
        sharpe([0.01, math.inf])


def test_skewness_and_kurtosis_manual_values():
    assert skewness([-1.0, 0.0, 1.0]) == pytest.approx(0.0)
    assert skewness([0.0, 0.0, 3.0]) == pytest.approx(2.0 / (2.0**1.5))
    assert kurtosis([-1.0, 0.0, 1.0]) == pytest.approx(1.5)


def test_expected_max_sharpe_boundaries_and_scaling():
    assert expected_max_sharpe(1, 0.04) == 0.0
    assert expected_max_sharpe(0, 0.04) == 0.0
    result = expected_max_sharpe(50, 0.04)
    assert result > 0.0
    assert expected_max_sharpe(500, 0.04) > result
    assert expected_max_sharpe(50, 0.04) / expected_max_sharpe(50, 0.01) == pytest.approx(2.0)
    with pytest.raises(ValueError):
        expected_max_sharpe(10, -0.01)


def test_deflated_sharpe_zero_and_one_boundaries():
    assert deflated_sharpe(1.5, 100, 0.0, 3.0, 1.5) == pytest.approx(0.5)
    assert deflated_sharpe(1.5, 1, 0.0, 3.0, 0.0) == 0.0
    assert deflated_sharpe(10.0, 100, 10.0, 3.0, 0.0) == 0.0
    below = deflated_sharpe(1.4, 100, 0.0, 3.0, 1.5)
    above = deflated_sharpe(1.6, 100, 0.0, 3.0, 1.5)
    assert 0.0 < below < 0.5 < above < 1.0
    with pytest.raises(ValueError):
        deflated_sharpe(math.inf, 100, 0.0, 3.0, 0.0)


def test_pbo_is_one_when_in_sample_winner_always_loses_out_of_sample():
    rows = [[0.02, -0.02]] * 8
    assert pbo_cscv(rows, splits=4) == pytest.approx(1.0)


def test_pbo_alternating_blocks_is_one_third():
    rows = [
        [0.04, 0.00],
        [0.02, 0.01],
        [0.00, 0.04],
        [0.01, 0.02],
        [0.04, 0.00],
        [0.02, 0.01],
        [0.00, 0.04],
        [0.01, 0.02],
    ]
    assert pbo_cscv(rows, splits=4) == pytest.approx(1 / 3)


def test_pbo_rejects_invalid_shapes():
    with pytest.raises(ValueError):
        pbo_cscv([[0.01, 0.02]] * 8, splits=3)
    with pytest.raises(ValueError):
        pbo_cscv([[0.01, 0.02]] * 8, splits=16)
    with pytest.raises(ValueError):
        pbo_cscv([[0.01]], splits=4)
    with pytest.raises(ValueError):
        pbo_cscv([], splits=4)
    with pytest.raises(ValueError):
        pbo_cscv([[0.01, 0.02], [0.01]], splits=4)
