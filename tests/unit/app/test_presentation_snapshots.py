from datetime import UTC, datetime
from types import SimpleNamespace

import app.telegram_bot as telegram_bot_module
from app.telegram_bot import (
    TelegramBotHandler,
    _meta_label_lines,
    _performance_report_lines,
)
from application.learning_alerts import EVENT_KINDS, LearningEvent, render_learning_event
from application.outcome_message import render_outcome
from application.performance_report import DrawdownSummary, PerformanceReport
from common.core import SignalType, TradingSignal
from domain.outcome import OutcomeEvent

FIXED_UTC = datetime(2026, 12, 14, 11, 0, tzinfo=UTC)


class FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 14, 10, 30, 45, tzinfo=tz or UTC)


def _signal(signal_type):
    return TradingSignal(
        symbol="BTC/USDT",
        signal_type=signal_type,
        entry_price=65120.3835350434,
        exit_price=70000.0,
        stop_loss=62000.0,
        timestamp=datetime(2026, 12, 14, 10, 0, tzinfo=UTC),
        timeframe="1d",
        confidence_score=72.5,
        reasons=["RSI oversold (Score: 1.20)", "MACD bullish cross"],
        risk_reward_ratio=3.4,
        predicted_profit=7.4,
        volume_analysis={"volume_ratio": 1.8},
        market_context={
            "trend": "bullish",
            "trend_strength": "STRONG",
            "market_condition": "oversold",
            "volatility": 2.5,
            "support_levels": [61000.0],
            "resistance_levels": [71000.0],
        },
        dynamic_levels={
            "primary_entry": 65120.3835350434,
            "secondary_entry": 64000.0,
            "primary_exit": 70000.0,
            "secondary_exit": 71000.0,
            "tight_stop": 63000.0,
            "wide_stop": 61000.0,
            "breakeven_point": 65120.0,
        },
        ml_confidence=0.65,
    )


def _handler(monkeypatch):
    monkeypatch.setattr(telegram_bot_module, "datetime", FixedDateTime)
    return TelegramBotHandler.__new__(TelegramBotHandler)


def _report():
    return PerformanceReport(
        report_version="performance-report-v2",
        mode="paper",
        as_of="2026-12-14T10:30:45Z",
        period_start="2026-12-01",
        period_end="2026-12-14",
        status="ok",
        total_resolved=12,
        exit_counts={"stop": 3, "target": 7, "expired": 2, "no_data": 1},
        win_rate=0.5833,
        profit_factor=1.85,
        expectancy_r=0.42,
        initial_equity=10000.0,
        final_equity=11050.0,
        total_return=0.105,
        max_drawdown=DrawdownSummary(
            depth=0.075,
            peak_index=3,
            trough_index=5,
            peak_time=None,
            trough_time=None,
            duration_trades=2,
        ),
        sharpe=1.234,
        sortino=2.345,
        parameters={},
        data_hash="abcdef1234567890",
        config_hash="x",
    )


def test_signal_message_buy_snapshot(monkeypatch):
    handler = _handler(monkeypatch)
    assert handler.format_signal_message(_signal(SignalType.BUY)) == [
        "*═══════════════════════*\n"
        "*📈 BUY SIGNAL*\n"
        "*BTC/USDT • 1d*\n"
        "*═══════════════════════*\n"
        "\n"
        "📅 *Date:* `2026-12-14 10:30:45`\n"
        "🎯 *Confidence:* `72.50%`\n"
        "➡️ *Entry:* `65120.38353504`\n"
        "✅ *Take Profit:* `70000.00000000`\n"
        "🛑 *Stop Loss:* `62000.00000000`\n"
        "⚖️ *Risk/Reward:* `3.40`\n"
        "💰 *Predicted Profit:* `7.40`\n"
        "🤖 *Heuristic Confidence:* `65.0%`",
        "*📊 MARKET CONTEXT*\n"
        "├ 📈 Trend: `bullish` \\(STRONG\\)\n"
        "├ 🔄 Condition: `oversold`\n"
        "├ 💨 Volatility: `2.50%`\n"
        "├ 🟢 Support: `61000.00000000`\n"
        "└ 🔴 Resistance: `71000.00000000`\n"
        "📊 *Volume Ratio:* `1.80x`",
        "*🎯 DYNAMIC LEVELS*\n"
        "├ 🟢 Primary Entry: `65120.38353504`\n"
        "├ 🟡 Secondary Entry: `64000.00000000`\n"
        "├ 🎯 Primary Exit: `70000.00000000`\n"
        "├ 🎯 Secondary Exit: `71000.00000000`\n"
        "├ 🛑 Tight Stop: `63000.00000000`\n"
        "├ 🛑 Wide Stop: `61000.00000000`\n"
        "└ ⚖️ Breakeven: `65120.00000000`",
        "\n*🧠 KEY ANALYSIS FACTORS*\n✅ RSI oversold \\(Score: 1\\.20\\)\n• MACD bullish cross",
        "\n*═══════════════════════*\n"
        "🤖 *Powered by AI Trading Bot*\n"
        "⚠️ *Risk Warning:* Trading involves risk\\. Always use proper risk management\\.",
    ]


def test_signal_message_sell_snapshot(monkeypatch):
    handler = _handler(monkeypatch)
    assert handler.format_signal_message(_signal(SignalType.SELL)) == [
        "*═══════════════════════*\n"
        "*📉 SELL SIGNAL*\n"
        "*BTC/USDT • 1d*\n"
        "*═══════════════════════*\n"
        "\n"
        "📅 *Date:* `2026-12-14 10:30:45`\n"
        "🎯 *Confidence:* `72.50%`\n"
        "➡️ *Entry:* `65120.38353504`\n"
        "✅ *Take Profit:* `70000.00000000`\n"
        "🛑 *Stop Loss:* `62000.00000000`\n"
        "⚖️ *Risk/Reward:* `3.40`\n"
        "💰 *Predicted Profit:* `7.40`\n"
        "🤖 *Heuristic Confidence:* `65.0%`",
        "*📊 MARKET CONTEXT*\n"
        "├ 📈 Trend: `bullish` \\(STRONG\\)\n"
        "├ 🔄 Condition: `oversold`\n"
        "├ 💨 Volatility: `2.50%`\n"
        "├ 🟢 Support: `61000.00000000`\n"
        "└ 🔴 Resistance: `71000.00000000`\n"
        "📊 *Volume Ratio:* `1.80x`",
        "*🎯 DYNAMIC LEVELS*\n"
        "├ 🟢 Primary Entry: `65120.38353504`\n"
        "├ 🟡 Secondary Entry: `64000.00000000`\n"
        "├ 🎯 Primary Exit: `70000.00000000`\n"
        "├ 🎯 Secondary Exit: `71000.00000000`\n"
        "├ 🛑 Tight Stop: `63000.00000000`\n"
        "├ 🛑 Wide Stop: `61000.00000000`\n"
        "└ ⚖️ Breakeven: `65120.00000000`",
        "\n*🧠 KEY ANALYSIS FACTORS*\n✅ RSI oversold \\(Score: 1\\.20\\)\n• MACD bullish cross",
        "\n*═══════════════════════*\n"
        "🤖 *Powered by AI Trading Bot*\n"
        "⚠️ *Risk Warning:* Trading involves risk\\. Always use proper risk management\\.",
    ]


def test_render_outcome_target_snapshot():
    event = OutcomeEvent(signal_id="sig-1", kind="target", price=70000.0, at=FIXED_UTC)
    assert render_outcome("BTC/USDT", "1d", "buy", 65000.0, event) == (
        "TP hit | BTC/USDT 1d BUY\n"
        "Entry: 65000.00000000\n"
        "Exit: 70000.00000000 (candle 2026-12-14T11:00:00+00:00)\n"
        "Move: +7.69%"
    )


def test_render_outcome_stop_snapshot():
    event = OutcomeEvent(signal_id="sig-1", kind="stop", price=62000.0, at=FIXED_UTC)
    assert render_outcome("BTC/USDT", "1d", "buy", 65000.0, event) == (
        "SL hit | BTC/USDT 1d BUY\n"
        "Entry: 65000.00000000\n"
        "Exit: 62000.00000000 (candle 2026-12-14T11:00:00+00:00)\n"
        "Move: -4.62%"
    )


def test_render_outcome_expired_snapshot():
    event = OutcomeEvent(signal_id="sig-1", kind="expired", price=66000.0, at=FIXED_UTC)
    assert render_outcome("BTC/USDT", "1d", "sell", 65000.0, event) == (
        "Expired | BTC/USDT 1d SELL\n"
        "Entry: 65000.00000000\n"
        "Exit: 66000.00000000 (candle 2026-12-14T11:00:00+00:00)\n"
        "Move: -1.54%"
    )


def test_render_learning_event_every_kind_snapshot():
    expected = {
        "drift_detected": (
            "[learning] drift_detected: BTC/USDT:1d:lstm | BTC/USDT 1d | version v3 | "
            "reasons: drift high; volume low | 2026-12-14T11:00:00Z"
        ),
        "failed": (
            "[learning] failed: BTC/USDT:1d:lstm | BTC/USDT 1d | version v3 | "
            "reasons: drift high; volume low | 2026-12-14T11:00:00Z"
        ),
        "promoted": (
            "[learning] promoted: BTC/USDT:1d:lstm | BTC/USDT 1d | version v3 | "
            "reasons: drift high; volume low | 2026-12-14T11:00:00Z"
        ),
        "promotion_failed": (
            "[learning] promotion_failed: BTC/USDT:1d:lstm | BTC/USDT 1d | version v3 | "
            "reasons: drift high; volume low | 2026-12-14T11:00:00Z"
        ),
        "rejected": (
            "[learning] rejected: BTC/USDT:1d:lstm | BTC/USDT 1d | version v3 | "
            "reasons: drift high; volume low | 2026-12-14T11:00:00Z"
        ),
    }
    assert set(expected) == set(EVENT_KINDS)
    for kind, text in expected.items():
        event = LearningEvent(
            kind=kind,
            key="BTC/USDT:1d:lstm",
            model_type="lstm",
            symbol="BTC/USDT",
            timeframe="1d",
            version="v3",
            reasons=("drift high", "volume low"),
            at=FIXED_UTC,
        )
        assert render_learning_event(event) == text


def test_performance_report_lines_snapshot():
    assert _performance_report_lines(_report()) == (
        "Trades: 12 | Status: ok\n"
        "Profit factor: 1.85 | Expectancy: 0.42R\n"
        "Return: 10.50% | MDD: -7.50%\n"
        "Sharpe: 1.23 | Sortino: 2.35\n"
        "No data: 1 | Data hash: abcdef12"
    )


def test_meta_label_lines_snapshot():
    fits = [
        SimpleNamespace(brier=0.12, bins=[1, 2], calibration_method="isotonic"),
        SimpleNamespace(brier=0.18, bins=[3], calibration_method="platt"),
    ]
    assert _meta_label_lines(fits) == (
        "\nMeta-label Brier: 0.1500 | Reliability bins: 3 | Calibration: isotonic,platt | Models: 2"
    )
    assert _meta_label_lines([]) == ""
    assert _performance_report_lines(_report(), fits) == (
        "Trades: 12 | Status: ok\n"
        "Profit factor: 1.85 | Expectancy: 0.42R\n"
        "Return: 10.50% | MDD: -7.50%\n"
        "Sharpe: 1.23 | Sortino: 2.35\n"
        "No data: 1 | Data hash: abcdef12\n"
        "Meta-label Brier: 0.1500 | Reliability bins: 3 | "
        "Calibration: isotonic,platt | Models: 2"
    )
