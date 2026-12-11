import math

import pytest

from domain.execution_model import (
    calibrate_impact_k,
    funding_payment,
    square_root_impact,
    walk_book,
)


def test_walk_book_buy_manual_average_and_slippage():
    fill = walk_book([(102.0, 5.0), (100.0, 10.0), (101.0, 10.0)], "buy", 15.0)
    assert fill.filled == pytest.approx(15.0)
    assert fill.avg_price == pytest.approx(1505.0 / 15.0)
    assert fill.slippage_fraction == pytest.approx((1505.0 / 15.0 - 100.0) / 100.0)
    assert fill.remaining == pytest.approx(0.0)


def test_walk_book_sell_manual_average_and_slippage():
    fill = walk_book([(98.0, 5.0), (100.0, 10.0)], "sell", 12.0)
    assert fill.filled == pytest.approx(12.0)
    assert fill.avg_price == pytest.approx(1196.0 / 12.0)
    assert fill.slippage_fraction == pytest.approx((100.0 - 1196.0 / 12.0) / 100.0)


def test_walk_book_partial_empty_and_zero_size_levels():
    partial = walk_book([(100.0, 2.0)], "buy", 5.0)
    assert (partial.filled, partial.remaining) == (2.0, 3.0)
    assert partial.avg_price == pytest.approx(100.0)
    assert walk_book([], "buy", 3.0).remaining == pytest.approx(3.0)
    zero_first = walk_book([(100.0, 0.0), (101.0, 1.0)], "buy", 1.0)
    assert zero_first.avg_price == pytest.approx(101.0)
    with pytest.raises(ValueError):
        walk_book([(100.0, 1.0)], "hold", 1.0)
    with pytest.raises(ValueError):
        walk_book([(-100.0, 1.0)], "buy", 1.0)
    with pytest.raises(ValueError):
        walk_book([(100.0, 1.0)], "buy", math.inf)


def test_square_root_impact_manual_value_and_boundaries():
    assert square_root_impact(100.0, 10000.0, 0.02, 0.5) == pytest.approx(0.001)
    assert square_root_impact(100.0, 0.0, 0.02, 0.5) is None
    assert square_root_impact(0.0, 10000.0, 0.02, 0.5) == pytest.approx(0.0)
    with pytest.raises(ValueError):
        square_root_impact(-1.0, 10000.0, 0.02, 0.5)
    with pytest.raises(ValueError):
        square_root_impact(100.0, 10000.0, -0.02, 0.5)


def test_funding_payment_manual_periods_and_signs():
    assert funding_payment(1000.0, "buy", 0.001, 25.0, 8.0) == pytest.approx(3.0)
    assert funding_payment(1000.0, "sell", 0.001, 25.0, 8.0) == pytest.approx(-3.0)
    assert funding_payment(1000.0, "buy", 0.001, 7.9, 8.0) == pytest.approx(0.0)
    with pytest.raises(ValueError):
        funding_payment(1000.0, "buy", 0.001, 8.0, 0.0)
    with pytest.raises(ValueError):
        funding_payment(1000.0, "buy", 0.001, -1.0, 8.0)


def test_calibrate_impact_k_manual_ratio_and_clamps():
    observations = [
        {"predicted_base": 0.1, "realized_fraction": 0.02},
        {"predicted_base": 0.2, "realized_fraction": 0.04},
    ]
    assert calibrate_impact_k(observations) == pytest.approx(0.2)
    assert calibrate_impact_k([]) == 1.0
    assert calibrate_impact_k([{"predicted_base": 0.0, "realized_fraction": 1.0}]) == 1.0
    assert calibrate_impact_k([{"predicted_base": 0.1, "realized_fraction": 10.0}]) == 5.0
    assert calibrate_impact_k([{"predicted_base": 1.0, "realized_fraction": 0.001}]) == 0.05
    with pytest.raises(ValueError):
        calibrate_impact_k([{"predicted_base": math.inf, "realized_fraction": 0.1}])
