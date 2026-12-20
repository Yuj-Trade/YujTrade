import pytest

from backtesting.trial_registry import TrialRegistry


@pytest.fixture
async def registry(tmp_path):
    instance = TrialRegistry(tmp_path / "trials.db")
    await instance.initialize()
    return instance


async def test_latest_study_summary_returns_most_recent_study(registry):
    await registry.record("old-study", "t1", {"x": 1}, 0.5, 10, [0.1, 0.2])
    await registry.record("new-study", "t1", {"x": 1}, 1.25, 10, [0.1, 0.2])
    await registry.record("new-study", "t2", {"x": 2}, 0.75, 10, [0.1, 0.2])

    summary = await registry.latest_study_summary()

    assert summary is not None
    assert summary.study_id == "new-study"
    assert summary.trials == 2
    assert summary.best_value == 1.25
    assert summary.deflated_sharpe is None
    assert summary.pbo is None


async def test_latest_study_summary_empty_registry_returns_none(registry):
    assert await registry.latest_study_summary() is None


async def test_latest_study_summary_missing_file_returns_none_without_creating(tmp_path):
    path = tmp_path / "missing" / "trials.db"
    registry = TrialRegistry(path)

    assert await registry.latest_study_summary() is None
    assert not path.exists()


async def test_sql_error_is_logged_and_returns_none(tmp_path):
    from config.logger import logger

    path = tmp_path / "corrupt.db"
    path.write_bytes(b"this is not a sqlite database")
    registry = TrialRegistry(path)
    records = []
    handler_id = logger.add(lambda m: records.append(str(m)), level="WARNING")
    try:
        result = await registry.latest_study_summary()
    finally:
        logger.remove(handler_id)

    assert result is None
    assert any("latest" in record.lower() or "trial" in record.lower() for record in records)
