import random

import pytest

from domain.portfolio_risk import cvar95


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
