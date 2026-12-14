from datetime import UTC, datetime

from application.performance_report import PerformanceConfig, build_performance_report
from domain.performance import ResolutionRecord

_AS_OF = datetime(2026, 10, 20, 12, tzinfo=UTC)


def _config():
    return PerformanceConfig(
        initial_cash=10000.0,
        risk_per_trade_pct=1.0,
        fee_rate=0.0,
        slippage_rate=0.0,
        rf_annual=0.0,
        periods_per_year=365.0,
        min_trades_for_ratios=3,
    )


def _record(signal_id, timeframe, created_at, exit_at):
    return ResolutionRecord(
        signal_id=signal_id,
        symbol="BTC/USDT",
        timeframe=timeframe,
        side="buy",
        entry=100.0,
        stop=90.0,
        target=120.0,
        created_at=created_at,
        exit_at=exit_at,
        exit_price=120.0 if exit_at is not None else None,
        exit_reason="target" if exit_at is not None else "no_data",
        candles_used=4,
        resolver_version="paper-resolution-v1",
    )


def test_report_duration_source_timestamps_for_monthly_records():
    records = [
        _record(
            "m1",
            "1M",
            datetime(2026, 1, 1, tzinfo=UTC),
            datetime(2026, 2, 1, tzinfo=UTC),
        ),
        _record(
            "m2",
            "1M",
            datetime(2026, 2, 1, tzinfo=UTC),
            datetime(2026, 3, 1, tzinfo=UTC),
        ),
    ]

    report = build_performance_report(records, _config(), _AS_OF)

    assert report.coverage["duration_source"] == "timestamps"


def test_report_duration_source_fixed_fallback_for_single_monthly_timestamp():
    records = [
        _record(
            "m1",
            "1M",
            datetime(2026, 1, 1, tzinfo=UTC),
            None,
        )
    ]

    report = build_performance_report(records, _config(), _AS_OF)

    assert report.coverage["duration_source"] == "fixed_fallback"


def test_report_duration_source_fixed_for_non_monthly_records():
    records = [
        _record(
            "h1",
            "1h",
            datetime(2026, 10, 1, 10, tzinfo=UTC),
            datetime(2026, 10, 1, 14, tzinfo=UTC),
        )
    ]

    report = build_performance_report(records, _config(), _AS_OF)

    assert report.coverage["duration_source"] == "fixed"
