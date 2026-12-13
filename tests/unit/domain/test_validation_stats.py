import math
import random

import pytest

from domain.validation_stats import (
    deflated_sharpe,
    expected_max_sharpe,
    kurtosis,
    pbo_cscv,
    sharpe,
    skewness,
    study_statistics,
    validation_gate_decision,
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


def _reference_sharpe(values):
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    if variance <= 0.0:
        return 0.0
    return mean / math.sqrt(variance)


def _reference_pbo(rows, splits):
    from itertools import combinations

    block_size = len(rows) // splits
    blocks = [list(range(index * block_size, (index + 1) * block_size)) for index in range(splits)]
    configurations = len(rows[0])
    failures = 0
    total = 0
    for combo in combinations(range(splits), splits // 2):
        combo_set = set(combo)
        is_rows = [row for block in combo for row in blocks[block]]
        oos_rows = [
            row for block in range(splits) if block not in combo_set for row in blocks[block]
        ]
        is_sharpes = [
            _reference_sharpe([rows[row][config] for row in is_rows])
            for config in range(configurations)
        ]
        oos_sharpes = [
            _reference_sharpe([rows[row][config] for row in oos_rows])
            for config in range(configurations)
        ]
        best = max(range(configurations), key=lambda config: is_sharpes[config])
        target = oos_sharpes[best]
        below = sum(1 for value in oos_sharpes if value < target)
        tied = sum(
            1 for config, value in enumerate(oos_sharpes) if config != best and value == target
        )
        rank = 1 + below + 0.5 * tied
        omega = min(1.0 - 1e-12, max(1e-12, rank / (configurations + 1.0)))
        if math.log(omega / (1.0 - omega)) <= 0.0:
            failures += 1
        total += 1
    return failures / total


def _seeded_matrix(seed, rows_count, configurations):
    rng = random.Random(seed)
    return [[rng.gauss(0.0, 0.02) for _ in range(configurations)] for _ in range(rows_count)]


def test_pbo_is_one_when_in_sample_winner_never_wins_out_of_sample():
    rows = [
        [-0.03, -0.01, 0.01],
        [0.04, 0.01, -0.03],
        [0.01, 0.04, -0.03],
        [-0.01, 0.00, 0.02],
        [-0.03, 0.01, 0.00],
        [-0.01, 0.02, 0.01],
        [-0.01, -0.03, 0.04],
        [-0.01, 0.01, 0.00],
    ]
    assert _reference_pbo(rows, splits=4) == pytest.approx(1.0)
    assert pbo_cscv(rows, splits=4) == pytest.approx(1.0)


def test_pbo_dominant_configuration_is_zero():
    rows = [[0.02 + 0.01 * (i % 2), -0.01 - 0.01 * (i % 2)] for i in range(8)]
    assert pbo_cscv(rows, splits=4) == pytest.approx(0.0)


@pytest.mark.parametrize(
    "seed,rows_count,configurations,splits",
    [(20261212, 16, 5, 4), (20261213, 32, 4, 8)],
)
def test_pbo_matches_reference_on_seeded_matrices(seed, rows_count, configurations, splits):
    rows = _seeded_matrix(seed, rows_count, configurations)
    result = pbo_cscv(rows, splits=splits)
    assert result == pytest.approx(_reference_pbo(rows, splits), abs=1e-12)
    assert 0.0 <= result <= 1.0


def test_pbo_uses_rows_in_the_last_block():
    rows = _seeded_matrix(20261214, 16, 3)
    changed = [list(row) for row in rows]
    for index in range(12, 16):
        changed[index] = [-value for value in changed[index]]
    assert pbo_cscv(changed, splits=4) == pytest.approx(_reference_pbo(changed, 4), abs=1e-12)
    assert pbo_cscv(rows, splits=4) != pytest.approx(pbo_cscv(changed, splits=4))


def _trial(trial_id, values, kind="walk_forward_oos", objective=9.9):
    return {
        "trial_id": trial_id,
        "sharpe": sharpe(values),
        "n_obs": len(values),
        "returns": list(values),
        "series_kind": kind,
        "objective": objective,
        "params": {},
    }


def test_study_statistics_excludes_legacy_rows():
    valid_a = _trial("a", [0.01, 0.02, 0.03, 0.02, 0.01, 0.02, 0.03, 0.02])
    valid_b = _trial("b", [-0.01, 0.0, 0.01, 0.0, -0.01, 0.0, 0.01, 0.0])
    legacy = _trial("old", [0.5] * 8, kind="legacy")
    legacy["sharpe"] = 99.0
    stats = study_statistics([valid_a, valid_b, legacy], 0.95, 4)
    assert stats["trials_total"] == 3
    assert stats["trials_valid"] == 2
    assert stats["best_trial_id"] == "a"
    assert stats["best_sharpe"] == pytest.approx(valid_a["sharpe"])


def test_study_statistics_benchmark_uses_valid_trial_count():
    rows = [
        _trial("a", [0.01, 0.02, 0.03, 0.02]),
        _trial("b", [0.02, 0.03, 0.04, 0.03]),
        _trial("c", [0.03, 0.04, 0.05, 0.04]),
    ]
    for index in range(5):
        rows.append(_trial(f"legacy-{index}", [0.5, 0.5, 0.5, 0.5], kind="legacy"))
    for row, value in zip(rows[:3], [0.5, 1.0, 1.5], strict=True):
        row["sharpe"] = value
    stats = study_statistics(rows, 0.95, 4)
    assert stats["trials_valid"] == 3
    assert stats["sharpe_variance"] == pytest.approx(0.25)
    assert stats["expected_max_sharpe"] == pytest.approx(expected_max_sharpe(3, 0.25))


def test_study_statistics_pbo_reasons():
    one = [_trial("a", [0.01, 0.02, 0.03, 0.02, 0.01, 0.02, 0.03, 0.02])]
    stats = study_statistics(one, 0.95, 4)
    assert stats["pbo"] is None
    assert stats["pbo_reason"] == "too_few_trials"

    mismatched = study_statistics([one[0], _trial("b", [0.01] * 16)], 0.95, 4)
    assert mismatched["pbo"] is None
    assert mismatched["pbo_reason"] == "length_mismatch"

    identical = study_statistics([one[0], _trial("b", one[0]["returns"])], 0.95, 4)
    assert identical["pbo"] is None
    assert identical["pbo_reason"] == "identical_configurations"

    dominant = study_statistics(
        [
            _trial("win", [0.03, 0.02] * 4),
            _trial("lose", [-0.02, -0.03] * 4),
        ],
        0.95,
        4,
    )
    assert dominant["pbo_reason"] == "ok"
    assert dominant["pbo"] == pytest.approx(0.0)


def test_study_statistics_pbo_invalid_splits_reason():
    rows = [
        _trial("a", [0.01, 0.02, 0.03, 0.02, 0.01, 0.02, 0.03, 0.02]),
        _trial("b", [-0.01, 0.0, 0.01, 0.0, -0.01, 0.0, 0.01, 0.0]),
    ]
    for splits in (5, 2, 16):
        stats = study_statistics(rows, 0.95, splits)
        assert stats["pbo"] is None
        assert stats["pbo_reason"] == "invalid_splits"


def test_study_statistics_pbo_indivisible_length_reason():
    rows = [
        _trial("a", [0.01, 0.02, 0.03, 0.02, 0.01, 0.02, 0.03, 0.02, 0.01, 0.02]),
        _trial("b", [-0.01, 0.0, 0.01, 0.0, -0.01, 0.0, 0.01, 0.0, -0.01, 0.0]),
    ]
    stats = study_statistics(rows, 0.95, 4)
    assert stats["pbo"] is None
    assert stats["pbo_reason"] == "length_mismatch"


def test_study_statistics_no_valid_rows_fails_closed():
    stats = study_statistics([_trial("old", [0.01] * 8, kind="legacy")], 0.95, 4)
    assert stats["trials_valid"] == 0
    assert stats["best_sharpe"] is None
    assert stats["best_trial_id"] is None
    assert stats["deflated_sharpe"] is None
    assert stats["dsr_passes"] is False
    assert stats["pbo_reason"] == "too_few_trials"


def test_validation_gate_decision_table():
    passing = {"deflated_sharpe": 0.99, "pbo": 0.2}
    assert validation_gate_decision(passing, 0.5, 0.95) == {"decision": "pass", "reasons": ()}
    low_dsr = validation_gate_decision({"deflated_sharpe": 0.9, "pbo": 0.2}, 0.5, 0.95)
    assert low_dsr["decision"] == "fail"
    assert low_dsr["reasons"] == ("dsr_below_threshold",)
    high_pbo = validation_gate_decision({"deflated_sharpe": 0.99, "pbo": 0.6}, 0.5, 0.95)
    assert high_pbo["reasons"] == ("pbo_above_threshold",)
    missing = validation_gate_decision({"deflated_sharpe": None, "pbo": None}, 0.5, 0.95)
    assert missing["decision"] == "fail"
    assert missing["reasons"] == ("dsr_unavailable", "pbo_unavailable")
    empty = validation_gate_decision({}, 0.5, 0.95)
    assert empty["decision"] == "fail"
    assert empty["reasons"] == ("dsr_unavailable", "pbo_unavailable")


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
