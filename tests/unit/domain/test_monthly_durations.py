from datetime import UTC, datetime

from domain.performance import durations_from_timestamps


def _ts(year, month, day=1):
    return datetime(year, month, day, tzinfo=UTC)


def test_monthly_durations_come_from_timestamps_with_last_reused():
    durations, source = durations_from_timestamps(
        [_ts(2026, 1), _ts(2026, 2), _ts(2026, 3)], fallback_minutes=43200.0
    )

    assert source == "timestamps"
    assert durations == [31 * 1440.0, 28 * 1440.0, 28 * 1440.0]


def test_thirty_day_month_duration():
    durations, source = durations_from_timestamps(
        [_ts(2026, 4), _ts(2026, 5), _ts(2026, 6)], fallback_minutes=43200.0
    )

    assert source == "timestamps"
    assert durations == [30 * 1440.0, 31 * 1440.0, 31 * 1440.0]


def test_fewer_than_two_timestamps_uses_fallback():
    assert durations_from_timestamps([], fallback_minutes=43200.0) == (
        [43200.0],
        "fixed_fallback",
    )
    assert durations_from_timestamps([_ts(2026, 2)], fallback_minutes=40320.0) == (
        [40320.0],
        "fixed_fallback",
    )
