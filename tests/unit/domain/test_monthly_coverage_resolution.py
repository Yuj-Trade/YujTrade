from datetime import UTC, datetime, timedelta

from domain.outcome import resolve_signal_outcome


def _candle(moment):
    return {
        "timestamp": moment,
        "open": 100.0,
        "high": 101.0,
        "low": 99.0,
        "close": 100.0,
        "volume": 10.0,
    }


def test_february_coverage_uses_actual_28_day_duration():
    created = datetime(2026, 2, 1, tzinfo=UTC)
    candles = [_candle(created)]
    actual = [timedelta(days=28)]
    fixed = timedelta(days=30)

    actual_resolution = resolve_signal_outcome(
        candles, "buy", 100.0, 90.0, 120.0, created, 24 * 29.0, actual
    )
    fixed_resolution = resolve_signal_outcome(
        candles, "buy", 100.0, 90.0, 120.0, created, 24 * 29.0, fixed
    )

    assert actual_resolution.exit_reason == "no_data"
    assert fixed_resolution.exit_reason == "expired"


def test_january_coverage_uses_actual_31_day_duration():
    created = datetime(2026, 1, 1, tzinfo=UTC)
    candles = [_candle(created)]
    actual = [timedelta(days=31)]
    fixed = timedelta(days=30)

    actual_resolution = resolve_signal_outcome(
        candles, "buy", 100.0, 90.0, 120.0, created, 24 * 30.5, actual
    )
    fixed_resolution = resolve_signal_outcome(
        candles, "buy", 100.0, 90.0, 120.0, created, 24 * 30.5, fixed
    )

    assert actual_resolution.exit_reason == "expired"
    assert fixed_resolution.exit_reason == "no_data"
