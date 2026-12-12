import random

import pytest

from domain.regime_hmm import (
    calibrate_state_multipliers,
    filter_states,
    fit_regime,
    standardize,
    state_names,
)


def _synthetic(seed=7):
    rng = random.Random(seed)
    low = [(rng.gauss(-2.0, 0.3), rng.gauss(-2.0, 0.3)) for _ in range(40)]
    high = [(rng.gauss(2.0, 0.3), rng.gauss(2.0, 0.3)) for _ in range(40)]
    return low + high


def test_standardize_manual_values():
    scaled, mean, deviation = standardize([(0.0, 10.0), (2.0, 20.0), (4.0, 30.0)])
    assert mean == (2.0, 20.0)
    assert deviation[0] == pytest.approx((8 / 3) ** 0.5)
    assert scaled[0] == pytest.approx((-1.224744871, -1.224744871))
    assert scaled[1] == pytest.approx((0.0, 0.0))


def test_standardize_rejects_bad_shapes():
    with pytest.raises(ValueError):
        standardize([])
    with pytest.raises(ValueError):
        standardize([(1.0, 2.0, 3.0)])


def test_state_names_order_by_first_mean():
    means = ((2.0, 0.0), (-1.0, 0.0), (0.0, 0.0))
    assert state_names(means) == ("bull", "bear", "neutral")
    assert state_names(((0.0, 0.0), (1.0, 1.0))) == ("state_0", "state_1")


def test_fit_regime_stores_standardization_statistics():
    observations = [(0.0, 10.0), (2.0, 20.0), (4.0, 30.0), (1.0, 15.0), (3.0, 25.0)]
    parameters, _ll, _threshold = fit_regime(observations, 2, 3, 5.0)
    assert parameters.observation_mean == pytest.approx((2.0, 20.0))
    assert parameters.observation_deviation == pytest.approx((2.0**0.5, 50.0**0.5))


def test_fit_regime_separates_two_known_clusters():
    observations = _synthetic()
    parameters, log_likelihood, threshold = fit_regime(observations, 2, 25, 5.0)
    assert len(parameters.means) == 2
    assert log_likelihood == pytest.approx(log_likelihood) and log_likelihood > -1000
    first_dims = sorted(mean[0] for mean in parameters.means)
    assert first_dims[1] - first_dims[0] > 1.0
    assert sum(parameters.initial) == pytest.approx(1.0)
    for row in parameters.transitions:
        assert sum(row) == pytest.approx(1.0)
    assert parameters.log_likelihood_threshold == pytest.approx(threshold)


def test_fit_regime_rejects_too_few_states_or_observations():
    with pytest.raises(ValueError):
        fit_regime(_synthetic(), 1, 5, 5.0)
    with pytest.raises(ValueError):
        fit_regime([(0.0, 0.0)], 2, 5, 5.0)


def test_filter_states_assigns_nearest_cluster_and_flags_unknown():
    observations = _synthetic()
    parameters, _, _ = fit_regime(observations, 2, 25, 5.0)
    _, mean, deviation = standardize(observations)
    low_state = parameters.state_names[min(range(2), key=lambda i: parameters.means[i][0])]
    high_state = parameters.state_names[max(range(2), key=lambda i: parameters.means[i][0])]
    filtered = filter_states([(-2.0, -2.0), (2.0, 2.0)], parameters, mean, deviation)
    assert [row["state"] for row in filtered] == [low_state, high_state]
    assert all(row["confidence"] > 0.9 for row in filtered)
    assert all(row["unknown"] is False for row in filtered)
    unknown = filter_states([(100.0, 100.0)], parameters, mean, deviation)
    assert unknown[0]["unknown"] is True
    assert filter_states([], parameters, mean, deviation) == []


def test_calibrate_state_multipliers_manual_values():
    result = calibrate_state_multipliers(
        {"bull": (8, 10), "bear": (1, 10), "tiny": (3, 3)}, 0.5, 5, 0.5, 1.5
    )
    assert result == {"bull": 1.5, "bear": 0.5, "tiny": 1.0}
    with pytest.raises(ValueError):
        calibrate_state_multipliers({"bull": (1, 2)}, 0.0, 1, 0.5, 1.5)
