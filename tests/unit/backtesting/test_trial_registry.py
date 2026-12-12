import sqlite3

import pytest

from backtesting.trial_registry import TrialRegistry
from domain.validation_stats import sharpe

OLD_SCHEMA = """
CREATE TABLE trials (
    study TEXT NOT NULL,
    trial_id TEXT NOT NULL,
    params_json TEXT NOT NULL,
    sharpe REAL NOT NULL,
    n_obs INTEGER NOT NULL,
    returns_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (study, trial_id)
);
"""


async def test_registry_migrates_old_schema_rows_as_legacy(tmp_path):
    path = tmp_path / "registry.db"
    connection = sqlite3.connect(path)
    connection.execute(OLD_SCHEMA)
    connection.execute(
        "INSERT INTO trials VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("study-a", "old-1", "{}", 9.9, 3, "[0.01, 0.02, 0.03]", "2026-01-01T00:00:00+00:00"),
    )
    connection.commit()
    connection.close()

    registry = TrialRegistry(path)
    rows = await registry.trials("study-a")
    assert len(rows) == 1
    assert rows[0]["series_kind"] == "legacy"
    assert rows[0]["objective"] is None
    assert rows[0]["sharpe"] == pytest.approx(9.9)

    columns = {
        row[1] for row in sqlite3.connect(path).execute("PRAGMA table_info(trials)").fetchall()
    }
    assert {"objective", "series_kind"} <= columns


async def test_registry_walk_forward_row_stores_series_statistics(tmp_path):
    registry = TrialRegistry(tmp_path / "registry.db")
    series = [0.01, -0.02, 0.03, 0.005, -0.01]
    await registry.record(
        "study-a",
        "t1",
        {"lr": 0.1},
        sharpe(series),
        len(series),
        series,
        objective=7.5,
        series_kind="walk_forward_oos",
    )
    rows = await registry.trials("study-a")
    assert rows[0]["series_kind"] == "walk_forward_oos"
    assert rows[0]["objective"] == pytest.approx(7.5)
    assert rows[0]["sharpe"] == pytest.approx(sharpe(series))
    assert rows[0]["n_obs"] == 5
    assert rows[0]["returns"] == series


async def test_registry_unavailable_row_stores_empty_series(tmp_path):
    registry = TrialRegistry(tmp_path / "registry.db")
    await registry.record(
        "study-a", "t2", {}, 0.0, 0, [], objective=1.25, series_kind="unavailable"
    )
    rows = await registry.trials("study-a")
    assert rows[0]["series_kind"] == "unavailable"
    assert rows[0]["n_obs"] == 0
    assert rows[0]["returns"] == []
    assert rows[0]["sharpe"] == 0.0
