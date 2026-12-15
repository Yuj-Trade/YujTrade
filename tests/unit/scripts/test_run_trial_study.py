import asyncio

import pytest

from scripts.run_trial_study import TrialOutcome, main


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
