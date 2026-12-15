from datetime import UTC, datetime

from application.performance_report import PerformanceConfig, build_performance_report
from application.weekly_report import build_weekly_report_text
from domain.performance import ResolutionRecord
from domain.presentation import format_optional, format_percent, format_ratio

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


def _record():
    return ResolutionRecord(
        signal_id="sig-1",
        symbol="BTC/USDT",
        timeframe="1h",
        side="buy",
        entry=100.0,
        stop=90.0,
        target=120.0,
        created_at=datetime(2026, 10, 1, 10, tzinfo=UTC),
        exit_at=datetime(2026, 10, 1, 14, tzinfo=UTC),
        exit_price=120.0,
        exit_reason="target",
        candles_used=4,
        resolver_version="paper-resolution-v1",
    )


def test_weekly_report_flag_off_returns_none():
    report = build_performance_report([_record()], _config(), _AS_OF)

    assert build_weekly_report_text(report, enabled=False) is None


def test_weekly_report_text_from_fixture():
    report = build_performance_report([_record()], _config(), _AS_OF)

    text = build_weekly_report_text(report, enabled=True)

    assert text is not None
    assert "Weekly report:" in text
    assert f"Profit factor: {format_optional(report.profit_factor, format_ratio)}" in text
    assert f"Return: {format_percent(report.total_return * 100)}" in text
    assert "Sharpe:" in text


def test_weekly_report_text_handles_missing_ratios():
    report = build_performance_report([], _config(), _AS_OF)

    text = build_weekly_report_text(report, enabled=True)

    assert text is not None
    assert "Profit factor: n/a" in text
