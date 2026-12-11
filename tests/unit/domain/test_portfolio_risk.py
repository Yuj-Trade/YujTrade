import random

import pytest

from domain.portfolio_risk import (
    budget_factor,
    cluster_labels,
    correlation,
    correlation_penalty,
    cvar95,
    distance_matrix,
    effective_bets,
    hrp_weights,
    leaf_order,
    portfolio_series,
    solve_scale,
)


def test_cvar95_tail_mean_manual_values():
    assert cvar95([]) == 0.0
    assert cvar95([-0.04] * 5 + [0.01] * 95) == pytest.approx(0.04)
    assert cvar95([0.02] * 20) == pytest.approx(-0.02)


@pytest.mark.xfail(
    strict=True,
    reason="R-15: CVaR95(book + k*candidate) is not monotonic non-decreasing in k; "
    "adding an uncorrelated candidate first lowers the tail. Owner decision needed.",
)
def test_cvar_is_monotonic_in_candidate_scale():
    rng = random.Random(20261211)
    for _ in range(500):
        book = [rng.gauss(0.0, 0.02) for _ in range(100)]
        candidate = [rng.gauss(0.0, 0.02) for _ in range(100)]
        values = [
            cvar95([book[t] + k * candidate[t] for t in range(100)])
            for k in (i / 20 for i in range(21))
        ]
        assert all(
            later >= earlier - 1e-12 for earlier, later in zip(values, values[1:], strict=True)
        )


def test_correlation_and_distance_manual_values():
    corr = correlation([[4.0, 2.0], [2.0, 9.0]])
    assert corr[0][0] == pytest.approx(1.0)
    assert corr[0][1] == pytest.approx(1 / 3)
    assert corr[1][0] == pytest.approx(1 / 3)
    assert distance_matrix([[1.0, 1.0], [1.0, 1.0]])[0][1] == pytest.approx(0.0)
    assert distance_matrix([[1.0, 0.0], [0.0, 1.0]])[0][1] == pytest.approx(0.5**0.5)
    assert distance_matrix([[1.0, 1.5], [1.5, 1.0]])[0][1] == pytest.approx(0.0)
    with pytest.raises(ValueError):
        correlation([[0.0, 0.0], [0.0, 1.0]])
    with pytest.raises(ValueError):
        correlation([[1.0, 2.0]])


def test_cluster_labels_and_leaf_order():
    identity = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    assert cluster_labels(identity, 0.7) == (0, 1, 2)
    assert sorted(leaf_order(identity)) == [0, 1, 2]
    ones = [[1.0] * 3 for _ in range(3)]
    assert cluster_labels(ones, 0.7) == (0, 0, 0)
    assert leaf_order([[1.0]]) == (0,)


def test_hrp_weights_manual_values():
    assert hrp_weights([[1.0, 0.0], [0.0, 4.0]], (0, 1)) == pytest.approx((0.8, 0.2))
    result = hrp_weights([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 3.0]], (0, 1, 2))
    assert result == pytest.approx((3 / 7, 3 / 7, 1 / 7))
    with pytest.raises(ValueError):
        hrp_weights([[1.0, 0.0], [0.0, 1.0]], (0, 0))


def test_portfolio_series_and_effective_bets_manual_values():
    series = portfolio_series([0.5, 0.5], [[0.02, 0.04], [0.04, 0.0]])
    assert series == pytest.approx((0.03, 0.02))
    assert effective_bets([1.0, 0.0], [[0.04, 0.0], [0.0, 0.09]]) == pytest.approx(1.0)
    assert effective_bets([0.5, 0.5], [[0.04, 0.0], [0.0, 0.04]]) == pytest.approx(2.0)
    with pytest.raises(ValueError):
        portfolio_series([0.5, 0.5], [[0.01], [0.01, 0.02]])


def test_solve_scale_cluster_and_vol_bindings():
    zeros = [0.0] * 20
    scale, binding = solve_scale(
        [0.4, 0.0],
        [0.0, 0.2],
        [1],
        0.1,
        10.0,
        1.0,
        [[0.0001, 0.0], [0.0, 0.0001]],
        zeros,
        zeros,
    )
    assert scale == pytest.approx(0.5)
    assert binding == "cluster"
    scale, binding = solve_scale(
        [1.0, 0.0],
        [0.0, 0.2],
        [1],
        10.0,
        0.1,
        1.0,
        [[0.04, 0.0], [0.0, 0.04]],
        zeros,
        zeros,
    )
    assert scale == pytest.approx(0.0)
    assert binding == "vol"
    scale, binding = solve_scale(
        [0.0, 0.0],
        [0.0, 0.0],
        [0],
        1.0,
        1.0,
        1.0,
        [[0.04, 0.0], [0.0, 0.04]],
        zeros,
        zeros,
    )
    assert (scale, binding) == (1.0, "none")


def test_correlation_penalty_and_budget_factor_manual_values():
    corr = [[1.0, 0.6], [-0.2, 1.0]]
    assert correlation_penalty(0, [(1, 1)], corr) == pytest.approx(0.6)
    assert correlation_penalty(0, [], corr) == 0.0
    assert correlation_penalty(1, [(0, -1)], corr) == 0.0
    with pytest.raises(ValueError):
        correlation_penalty(5, [], corr)
    assert budget_factor(0.5, 0.25, 0.1) == pytest.approx(1.05)
    assert budget_factor(0.1, 1.0, 10.0) == pytest.approx(0.8)
    assert budget_factor(1.0, 0.0, 10.0) == pytest.approx(1.2)
