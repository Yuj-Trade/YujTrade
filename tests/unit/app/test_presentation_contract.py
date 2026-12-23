import ast
import asyncio
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from telegram.constants import ParseMode

import app.telegram_bot as telegram_bot_module
from app.telegram_bot import (
    TelegramBotHandler,
    _meta_label_lines,
    _performance_report_lines,
    escape_markdown_v2,
)
from application.performance_report import DrawdownSummary, PerformanceReport
from common.core import SignalType, TradingSignal

ROOT = Path(__file__).resolve().parents[3]
SEND_NAMES = {"reply_text", "send_message", "edit_message_text", "_send_message_with_retry"}
RESERVED = set("_*[]()~`>#+-=|{}.!\\")
HOSTILE = "A_B*C[D]E(F)G~H`I>J#K+L-M=N|O{P}Q.R!S\\T"

PLAIN_TEXT_ALLOWLIST = {
    "app/telegram_bot.py:TelegramOutcomeNotifier.send": (
        "C2 event notifications: outcome and learning pushes sent through "
        "TelegramOutcomeNotifier.send are plain text with no parse_mode"
    ),
    "app/telegram_bot.py:TelegramBotHandler._is_admin": (
        "static unauthorized refusal with no dynamic values, sent as plain text"
    ),
    "app/telegram_bot.py:TelegramBotHandler.maybe_send_daily_digest": (
        "scheduled daily digest is a plain-text push of counts and localized "
        "profile text, sent without Markdown markers"
    ),
    "app/telegram_bot.py:TelegramBotHandler.maybe_send_source_health_alerts": (
        "scheduled source-health alerts are plain-text C2 pushes of "
        "transition notices, sent without Markdown markers"
    ),
    "app/telegram_bot.py:TelegramBotHandler.maybe_send_weekly_report": (
        "scheduled weekly report is a plain-text C2 push built from the "
        "existing performance report, sent without Markdown markers"
    ),
}


def _call_name(node):
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    if isinstance(node.func, ast.Name):
        return node.func.id
    return ""


def _send_sites(path, qualname_stack, tree):
    sites = []
    for child in ast.iter_child_nodes(tree):
        if isinstance(child, ast.ClassDef):
            sites.extend(_send_sites(path, (*qualname_stack, child.name), child))
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            sites.extend(_send_sites(path, (*qualname_stack, child.name), child))
        else:
            if isinstance(child, ast.Call) and _call_name(child) in SEND_NAMES:
                has_parse_mode = any(keyword.arg == "parse_mode" for keyword in child.keywords)
                has_kwargs = any(keyword.arg is None for keyword in child.keywords)
                sites.append(
                    (
                        f"{path}:{'.'.join(qualname_stack)}",
                        child.lineno,
                        _call_name(child),
                        has_parse_mode or has_kwargs,
                    )
                )
            sites.extend(_send_sites(path, qualname_stack, child))
    return sites


def test_every_send_call_has_parse_mode_or_is_allowlisted_plain_text():
    violations = []
    plain_sites = []
    for root_name in ("app", "application", "services", "trading"):
        for path in sorted((ROOT / root_name).rglob("*.py")):
            relative = path.relative_to(ROOT).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for owner, lineno, name, covered in _send_sites(relative, (), tree):
                if covered:
                    continue
                if owner in PLAIN_TEXT_ALLOWLIST:
                    plain_sites.append(owner)
                else:
                    violations.append(f"{owner}:{lineno} {name} has no parse_mode")
    assert violations == []
    assert set(plain_sites) == set(PLAIN_TEXT_ALLOWLIST)
    assert "app/telegram_bot.py:TelegramOutcomeNotifier.send" in PLAIN_TEXT_ALLOWLIST
    assert all(PLAIN_TEXT_ALLOWLIST.values())


def _violations(text, allow_bold=False):
    problems = []
    in_code = False
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\":
            following = text[index + 1] if index + 1 < len(text) else ""
            if in_code and following not in ("`", "\\"):
                problems.append(f"stray escape inside code span before {following!r}")
            elif not following or not (following in RESERVED or following == "\\"):
                problems.append(f"dangling escape before {following!r}")
            index += 2
            continue
        if char == "`":
            in_code = not in_code
            index += 1
            continue
        if in_code:
            index += 1
            continue
        if char in RESERVED and not (allow_bold and char == "*"):
            problems.append(f"unescaped {char!r}")
        index += 1
    if in_code:
        problems.append("unterminated code span")
    return problems


def _unescape(text):
    result = []
    index = 0
    while index < len(text):
        if text[index] == "\\" and index + 1 < len(text):
            result.append(text[index + 1])
            index += 2
        else:
            result.append(text[index])
            index += 1
    return "".join(result)


class FixedDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 12, 14, 10, 30, 45, tzinfo=tz or UTC)


def _hostile_signal():
    return TradingSignal(
        symbol=HOSTILE,
        signal_type=SignalType.BUY,
        entry_price=65000.0,
        exit_price=70000.0,
        stop_loss=62000.0,
        timestamp=datetime(2026, 12, 14, 10, 0, tzinfo=UTC),
        timeframe=HOSTILE,
        confidence_score=72.5,
        reasons=[HOSTILE, f"{HOSTILE} (Score: 1.20)"],
        risk_reward_ratio=3.4,
        predicted_profit=7.4,
        volume_analysis={"volume_ratio": 1.8},
        market_context={
            "trend": HOSTILE,
            "trend_strength": HOSTILE,
            "market_condition": HOSTILE,
            "volatility": 2.5,
            "support_levels": [61000.0],
            "resistance_levels": [71000.0],
        },
        dynamic_levels={
            "primary_entry": 65000.0,
            "secondary_entry": 64000.0,
            "primary_exit": 70000.0,
            "secondary_exit": 71000.0,
            "tight_stop": 63000.0,
            "wide_stop": 61000.0,
            "breakeven_point": 65000.0,
        },
    )


def test_signal_message_escapes_every_reserved_character(monkeypatch):
    monkeypatch.setattr(telegram_bot_module, "datetime", FixedDateTime)
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    messages = handler.format_signal_message(_hostile_signal())
    for message in messages:
        assert _violations(message, allow_bold=True) == []
    joined = "\n".join(messages)
    assert _unescape(joined).count(HOSTILE) >= 5


def _report(status):
    return PerformanceReport(
        report_version="performance-report-v2",
        mode="paper",
        as_of="2026-12-14T10:30:45Z",
        period_start="2026-12-01",
        period_end="2026-12-14",
        status=status,
        total_resolved=12,
        exit_counts={"no_data": 1},
        win_rate=0.5,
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


def test_performance_and_meta_label_lines_survive_caller_escaping():
    fits = [SimpleNamespace(brier=0.15, bins=[1], calibration_method=HOSTILE)]
    raw = _performance_report_lines(_report(HOSTILE), fits)
    assert HOSTILE in raw
    assert HOSTILE in _meta_label_lines(fits)
    escaped = escape_markdown_v2(raw)
    assert _violations(escaped) == []
    assert _unescape(escaped) == raw


def test_paper_reply_path_escapes_dynamic_values():
    trading_service = MagicMock(name="TradingService")
    signal = MagicMock(name="Signal")
    signal.symbol = HOSTILE
    signal.timeframe = HOSTILE
    trading_service.run_paper_candidates = AsyncMock(return_value=[signal])
    trading_service.execute_signal = AsyncMock(return_value={"ok": True})
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.trading_service = trading_service
    handler.config_manager = MagicMock(name="ConfigManager")
    handler.admin_chat_id = "123"
    update = MagicMock(name="Update")
    update.message.reply_text = AsyncMock()
    context = MagicMock(name="Context")
    context.args = ["1h"]
    context.chat_data = {}

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        asyncio.run(handler.paper_command(update, context))

    assert update.message.reply_text.await_count == 1
    call = update.message.reply_text.await_args_list[0]
    assert call.kwargs["parse_mode"] == ParseMode.MARKDOWN_V2
    text = str(call.args[0])
    assert _violations(text) == []
    assert _unescape(text) == f"Paper order accepted: {HOSTILE} {HOSTILE}"
