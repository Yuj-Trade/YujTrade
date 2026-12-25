import asyncio
import hmac
import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TimedOut
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.request import HTTPXRequest

from app.bot_i18n import t as bot_t
from app.profile_i18n import profile_language
from app.telegram_paging import paginate_lines
from application.outcome_ports import NotificationDeliveryError
from application.performance_report import PerformanceReport
from application.telegram_read_ports import (
    EventFeedPort,
    ModelStatusPort,
    OutcomeHistoryPort,
    SourceHealthPort,
    ValidationStatusPort,
)
from common.constants import LONG_TERM_CONFIG
from common.core import TradingSignal
from config.logger import logger
from config.profile_schema import chained_getter
from config.settings import ConfigManager
from domain.presentation import (
    format_four_decimals,
    format_grouped_ratio,
    format_grouped_whole,
    format_one_decimal,
    format_optional,
    format_percent,
    format_price,
    format_ratio,
    format_six_decimals,
    format_whole,
)
from services.trading_service import TradingService
from trading.risk_manager import build_risk_config
from utils.background_manager import BackgroundTaskManager


def _focus_label(config_manager: Any) -> str:
    get = chained_getter(config_manager, LONG_TERM_CONFIG.get)
    focus = get("focus_timeframes", [])
    return ", ".join(focus) if focus else "all timeframes"


def _quick_timeframes(config_manager: Any) -> list[str]:
    timeframe = config_manager.get("quick_analyze_timeframe", "1h") or "1h"
    return [str(timeframe)]


TELEGRAM_SEND_ATTEMPTS = 3

_ANY_TOOL = {
    "name": "answer_question",
    "description": ("Answer an operator question, optionally after calling a read-only tool."),
    "input_schema": {
        "type": "object",
        "properties": {
            "answer": {"type": "string"},
            "tool": {"type": "string"},
            "arguments": {"type": "object"},
        },
        "required": [],
    },
}

_INVALID_EXCHANGE = object()


MARKDOWN_V2_RESERVED = "_*[]()~`>#+-=|{}.!\\"


def escape_markdown_v2(text: str) -> str:
    return "".join(f"\\{char}" if char in MARKDOWN_V2_RESERVED else char for char in str(text))


def escape_code_span(text: str) -> str:
    return str(text).replace("\\", "\\\\").replace("`", "\\`")


def _number(value: float | None, suffix: str = "") -> str:
    return format_optional(value, lambda number: f"{format_ratio(number)}{suffix}")


def _notification_config(config_manager: Any) -> Any:
    config = getattr(config_manager, "config", None)
    return config if isinstance(config, dict) else config_manager


def _read_weekly_report_state(path: Path) -> str:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        if path.exists():
            logger.debug(f"Weekly report state unreadable: {exc}")
        return ""
    return str(payload.get("week", "")) if isinstance(payload, dict) else ""


def _write_weekly_report_state(path: Path, week_key: str) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
        temporary.write_text(json.dumps({"week": week_key}, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    except OSError as exc:
        logger.warning(f"Weekly report state write failed: {exc}")
        return False
    return True


def _source_health_transition_pending(previous: dict, current: dict) -> bool:
    healthy_pair = ("healthy", "degraded")
    degraded_pair = ("degraded", "healthy")
    return any(
        (previous.get(name), status) in (healthy_pair, degraded_pair)
        for name, status in current.items()
    )


def _meta_label_lines(metrics: Any) -> str:
    fits = metrics if isinstance(metrics, list) else []
    if not fits:
        return ""
    brier = sum(float(item.brier) for item in fits) / len(fits)
    bins = sum(len(item.bins) for item in fits)
    methods = sorted({str(item.calibration_method) for item in fits})
    return (
        f"\nMeta-label Brier: {format_four_decimals(brier)} | "
        f"Reliability bins: {bins} | "
        f"Calibration: {','.join(methods) if methods else 'none'} | "
        f"Models: {len(fits)}"
    )


def _performance_report_lines(report: PerformanceReport, meta_label_metrics: Any = None) -> str:
    drawdown = report.max_drawdown
    return (
        f"Trades: {report.total_resolved} | Status: {report.status}\n"
        f"Profit factor: {_number(report.profit_factor)} | "
        f"Expectancy: {_number(report.expectancy_r, 'R')}\n"
        f"Return: {_number(report.total_return * 100, '%')} | "
        f"MDD: {_number(-drawdown.depth * 100, '%')}\n"
        f"Sharpe: {_number(report.sharpe)} | Sortino: {_number(report.sortino)}\n"
        f"No data: {report.exit_counts.get('no_data', 0)} | "
        f"Data hash: {report.data_hash[:8]}"
        f"{_meta_label_lines(meta_label_metrics)}"
    )


class TelegramOutcomeNotifier:
    def __init__(
        self,
        bot: Bot,
        chat_id: str,
        *,
        is_muted: Callable[[], bool] | None = None,
    ) -> None:
        self._bot = bot
        self._chat_id = chat_id
        self._is_muted = is_muted

    async def send(self, text: str) -> None:
        if self._is_muted is not None and self._is_muted():
            logger.info("Outcome notification skipped (muted).")
            return
        try:
            await self._bot.send_message(chat_id=self._chat_id, text=text)
        except RetryAfter as exc:
            raise NotificationDeliveryError(str(exc), permanent=False) from exc
        except BadRequest as exc:
            raise NotificationDeliveryError(str(exc), permanent=True) from exc
        except Forbidden as exc:
            raise NotificationDeliveryError(str(exc), permanent=True) from exc
        except TimedOut as exc:
            raise NotificationDeliveryError(str(exc), permanent=False) from exc
        except NetworkError as exc:
            raise NotificationDeliveryError(str(exc), permanent=False) from exc


class TelegramBotHandler:
    def __init__(
        self,
        bot_token: str,
        admin_chat_id: str,
        config_manager: ConfigManager,
        trading_service: TradingService,
        background_tasks: BackgroundTaskManager,
        market_data_provider: Any = None,
        model_status_port: ModelStatusPort | None = None,
        outcome_history_port: OutcomeHistoryPort | None = None,
        event_feed_port: EventFeedPort | None = None,
        validation_status_port: ValidationStatusPort | None = None,
        source_health_port: SourceHealthPort | None = None,
    ):
        self.config_manager = config_manager
        self.trading_service = trading_service
        self.background_tasks = background_tasks
        self.market_data_provider = market_data_provider
        self.model_status_port = model_status_port
        self.outcome_history_port = outcome_history_port
        self.event_feed_port = event_feed_port
        self.validation_status_port = validation_status_port
        self.source_health_port = source_health_port
        self.admin_chat_id = admin_chat_id.strip() if admin_chat_id else None
        self._digest_sent_for = ""
        self._source_health_previous: dict[str, str] = {}
        self._source_health_last_alert_at: dict = {}

        if not self.admin_chat_id:
            logger.error("CRITICAL: Admin Chat ID is not configured!")
        else:
            logger.info(f"Admin Chat ID configured (ends in {self._admin_suffix()}).")

        request = HTTPXRequest(
            http_version="1.1",
            connection_pool_size=10,
            connect_timeout=10.0,
            read_timeout=10.0,
            write_timeout=10.0,
            pool_timeout=10.0,
        )

        self.application = ApplicationBuilder().token(bot_token).request(request).build()
        self._register_handlers()

    def _register_handlers(self):
        self.application.add_handler(CommandHandler("start", self.start))
        self.application.add_handler(CommandHandler("status", self.status))
        self.application.add_handler(CommandHandler("signals", self.signals_command))
        self.application.add_handler(CommandHandler("paper", self.paper_command))
        self.application.add_handler(CommandHandler("performance", self.performance_command))
        self.application.add_handler(CommandHandler("risk", self.risk_command))
        self.application.add_handler(CommandHandler("portfolio", self.portfolio_command))
        self.application.add_handler(CommandHandler("models", self.models_command))
        self.application.add_handler(CommandHandler("outcomes", self.outcomes_command))
        self.application.add_handler(CommandHandler("digest", self.digest_command))
        self.application.add_handler(CommandHandler("validation", self.validation_command))
        self.application.add_handler(CommandHandler("events", self.events_command))
        self.application.add_handler(CommandHandler("health", self.health_command))
        self.application.add_handler(CommandHandler("explain", self.explain_command))
        self.application.add_handler(CommandHandler("ask", self.ask_command))
        self.application.add_handler(CommandHandler("exchanges", self.exchanges_command))
        self.application.add_handler(
            CommandHandler("exchange_status", self.exchange_status_command)
        )
        self.application.add_handler(
            CommandHandler("exchange_execute", self.exchange_execute_command)
        )
        self.application.add_handler(CommandHandler("exchange_halt", self.exchange_halt_command))
        self.application.add_handler(
            CommandHandler("exchange_resume", self.exchange_resume_command)
        )
        self.application.add_handler(
            CommandHandler("exchange_cancel", self.exchange_cancel_command)
        )
        self.application.add_handler(CallbackQueryHandler(self.button_callback))
        self.application.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message)
        )
        self.application.add_error_handler(self.handle_error)

    async def handle_error(self, update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        error = getattr(context, "error", None)
        if isinstance(error, (TimedOut, NetworkError)):
            logger.warning(f"Telegram transport error during update handling: {error}")
            return
        if isinstance(error, RetryAfter):
            logger.warning(f"Telegram rate limited; retry after {error.retry_after}s")
            return
        if isinstance(error, Forbidden):
            logger.warning(f"Telegram refused delivery: {error}")
            return
        if isinstance(error, BadRequest):
            logger.warning(f"Telegram rejected the request: {error}")
            return
        logger.opt(exception=error).error(f"Unhandled error while processing an update: {error}")

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        keyboard = [
            [InlineKeyboardButton("⚡ Quick Analyze (1h)", callback_data="quick_analyze")],
            [
                InlineKeyboardButton(
                    f"📊 Full Analyze ({_focus_label(self.config_manager)})",
                    callback_data="full_analyze",
                )
            ],
            [InlineKeyboardButton("⚙️ Profile", callback_data="profile_menu")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        welcome_text = (
            "Welcome to the Long-term Trading Signal Bot! 🤖\n\n"
            "Choose your analysis type:\n"
            "• *Quick Analyze*: Only 1h timeframe ⚡\n"
            f"• *Full Analyze*: Long-term timeframes ({_focus_label(self.config_manager)}) 📊"
        )
        try:
            await update.message.reply_text(
                escape_markdown_v2(welcome_text),
                reply_markup=reply_markup,
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        except (TimedOut, NetworkError) as exc:
            logger.warning(f"Telegram start reply skipped, transport unavailable: {exc}")

    async def button_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        if not await self._is_admin(update, context):
            return
        if query.data == "quick_analyze":
            await self.quick_analyze(update, context)
        elif query.data == "full_analyze":
            await self.full_analyze(update, context)
        elif query.data == "profile_menu":
            await self.open_profile_menu(update, context)
        elif str(query.data).startswith("pf:"):
            if await self._is_admin(update, context):
                await self._profile_menu().route(str(query.data), update, context)

    async def quick_analyze(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        text = "Starting Quick Analyze (1h timeframe)... ⏳"
        if query:
            await query.edit_message_text(
                escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2
            )
            chat_id = str(query.message.chat_id)
        else:
            await context.bot.send_message(
                self.admin_chat_id, escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2
            )
            chat_id = self.admin_chat_id

        async def analysis_task():
            signals = await self.trading_service.run_quick_analysis(
                _quick_timeframes(self.config_manager)
            )

            await self.send_signals_to_telegram(
                signals,
                chat_id,
                "✅ Quick Analyze completed.",
                self._no_signals_text("❌ No signals found on 1h timeframe."),
            )

        self.background_tasks.create_task(analysis_task(), name=f"QuickAnalyze-{chat_id}")

    async def full_analyze(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        text = f"Starting Full Analyze ({_focus_label(self.config_manager)})... ⏳"
        if query:
            await query.edit_message_text(
                escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2
            )
            chat_id = str(query.message.chat_id)
        else:
            await context.bot.send_message(
                self.admin_chat_id, escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2
            )
            chat_id = self.admin_chat_id

        async def analysis_task():
            signals = await self.trading_service.run_analysis_for_all_symbols()
            await self.send_signals_to_telegram(
                signals,
                chat_id,
                "✅ Full Analyze completed.",
                self._no_signals_text("❌ No signals found across all timeframes."),
            )

        self.background_tasks.create_task(analysis_task(), name=f"FullAnalyze-{chat_id}")

    def _no_signals_text(self, base_text: str) -> str:
        if getattr(self.trading_service, "last_errors", 0):
            return (
                f"{base_text} ⚠️ "
                f"({self.trading_service.last_errors} analysis task(s) failed — "
                "check logs for details.)"
            )
        return base_text

    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if await self._is_admin(update, context):
            text = "Bot is operational. ✅"
            await update.message.reply_text(
                escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2
            )

    async def signals_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        args = context.args or []
        timeframe = args[0] if args else ""
        try:
            signals = await self.trading_service.run_quick_analysis(
                [timeframe] if timeframe else ["1h"]
            )
        except Exception as e:
            logger.opt(exception=True).debug(f"Quick analysis unavailable: {e}")
            signals = []
        if not signals:
            await update.message.reply_text(
                escape_markdown_v2("No signals right now."), parse_mode=ParseMode.MARKDOWN_V2
            )
            return
        for signal in signals[:5]:
            for message in self.format_signal_message(signal):
                await update.message.reply_text(message, parse_mode=ParseMode.MARKDOWN_V2)

    async def paper_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        timeframe = (context.args or ["1h"])[0]
        try:
            signals = await self.trading_service.run_paper_candidates([timeframe])
        except Exception as e:
            logger.opt(exception=True).debug(f"Quick analysis unavailable: {e}")
            signals = []
        if not signals:
            await update.message.reply_text(
                escape_markdown_v2("No signals available for paper execution."),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return
        for signal in signals:
            try:
                result = await self.trading_service.execute_signal(signal, mode="paper")
            except Exception as e:
                logger.opt(exception=True).error(
                    f"Paper execution failed for {signal.symbol} {signal.timeframe}: {e}"
                )
                await update.message.reply_text(
                    escape_markdown_v2(
                        f"Paper order rejected: {signal.symbol} {signal.timeframe} (error)"
                    ),
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
                continue
            status = "accepted" if result.get("ok") else "rejected"
            await update.message.reply_text(
                escape_markdown_v2(f"Paper order {status}: {signal.symbol} {signal.timeframe}"),
                parse_mode=ParseMode.MARKDOWN_V2,
            )

    async def performance_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        try:
            summary = self.trading_service.signal_tracker.get_performance_summary()
        except Exception as e:
            logger.opt(exception=True).debug(f"Performance summary unavailable: {e}")
            summary = {}
        text = (
            f"Total: {summary.get('total', 0)} | "
            f"Win rate: {summary.get('win_rate', 0.0):.1f}% | "
            f"Pending: {summary.get('pending', 0)}"
        )
        report = None
        try:
            report = await self.trading_service.build_performance_report(datetime.now(UTC))
        except Exception as e:
            logger.opt(exception=True).debug(f"Performance report unavailable: {e}")
        if report is not None:
            meta_label_metrics = getattr(self.trading_service, "meta_label_metrics", None)
            metrics = meta_label_metrics() if callable(meta_label_metrics) else None
            text = f"{text}\n{_performance_report_lines(report, metrics)}"
        await update.message.reply_text(escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2)

    async def risk_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        try:
            cfg = build_risk_config(self.config_manager)
            from trading.portfolio_risk_service import build_portfolio_risk_config

            pf = build_portfolio_risk_config(self.config_manager)
            text = (
                f"Risk per trade: {cfg.risk_per_trade_pct}% | "
                f"Max exposure: {cfg.max_portfolio_exposure_pct}% | "
                f"Max positions: {cfg.max_concurrent_positions} | "
                f"Portfolio risk mode: {pf.mode}"
            )
        except Exception as e:
            logger.opt(exception=True).debug(f"Risk config unavailable: {e}")
            text = "Risk config unavailable."
        await update.message.reply_text(escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2)

    async def portfolio_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        try:
            snap = await self.trading_service.portfolio_snapshot()
            text = (
                f"Equity: {snap.get('equity', 0):.2f} | "
                f"Cash: {snap.get('cash', 0):.2f} | "
                f"Exposure: {snap.get('exposure_pct', 0):.1f}% | "
                f"Open: {snap.get('open_positions', 0)} | "
                f"Unrealized: {snap.get('unrealized_pnl', 0):.2f} | "
                f"Realized: {snap.get('realized_pnl', 0):.2f}"
            )
        except Exception as e:
            logger.opt(exception=True).debug(f"Portfolio snapshot unavailable: {e}")
            text = "Portfolio unavailable."
        await update.message.reply_text(escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2)

    async def models_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        lang = profile_language(self.config_manager)
        if self.model_status_port is None:
            await update.message.reply_text(
                escape_markdown_v2(bot_t(lang, "unavailable")),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return
        rows = await self.model_status_port.statuses()
        registered = [row for row in rows if row.versions > 0 or row.current_version is not None]
        if not registered:
            lines = [bot_t(lang, "no_models")]
        else:
            lines = [
                bot_t(
                    lang,
                    "models_line",
                    symbol=row.symbol,
                    timeframe=row.timeframe,
                    model_type=row.model_type,
                    version=row.current_version or "none",
                    versions=row.versions,
                    verification=row.verification,
                )
                for row in registered
            ]
        escaped_lines = [escape_markdown_v2(line) for line in lines]
        for chunk in paginate_lines(escaped_lines):
            await update.message.reply_text(chunk, parse_mode=ParseMode.MARKDOWN_V2)

    async def outcomes_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        lang = profile_language(self.config_manager)
        args = list(getattr(context, "args", []) or [])
        limit = 10
        if args:
            try:
                limit = int(args[0])
            except (TypeError, ValueError):
                limit = -1
            if limit < 1 or limit > 20:
                await update.message.reply_text(
                    escape_markdown_v2(bot_t(lang, "usage_outcomes")),
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
                return
        if self.outcome_history_port is None:
            await update.message.reply_text(
                escape_markdown_v2(bot_t(lang, "unavailable")),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return
        rows = await self.outcome_history_port.recent(limit)
        if not rows:
            lines = [bot_t(lang, "no_outcomes")]
        else:
            lines = [
                bot_t(
                    lang,
                    "outcome_line",
                    timestamp=row.timestamp.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    symbol=row.symbol,
                    timeframe=row.timeframe,
                    side=row.side.upper(),
                    kind=row.kind,
                    move=format_optional(
                        row.move_percent, lambda value: format_percent(value, signed=True)
                    ),
                )
                for row in rows
            ]
        escaped_lines = [escape_markdown_v2(line) for line in lines]
        for chunk in paginate_lines(escaped_lines):
            await update.message.reply_text(chunk, parse_mode=ParseMode.MARKDOWN_V2)

    async def health_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        errors = getattr(self.trading_service, "last_errors", 0)
        try:
            sources = self.trading_service.market_data_provider.source_health.snapshot()
            n_untested = sum(1 for v in sources.values() if not (v.get("success") or v.get("fail")))
            n_ok = sum(
                1 for v in sources.values() if v.get("ok") and (v.get("success") or v.get("fail"))
            )
            src_text = f"Sources: {n_ok}/{len(sources)} healthy ({n_untested} untested)"
        except Exception as e:
            logger.opt(exception=True).debug(f"Source health unavailable: {e}")
            src_text = "Sources: n/a"
        try:
            snap = await self.trading_service.portfolio_snapshot()
            pf_text = (
                f"Equity: {snap.get('equity', 0):.0f} | "
                f"Exposure: {snap.get('exposure_pct', 0):.1f}% | "
                f"Open: {snap.get('open_positions', 0)}"
            )
        except Exception as e:
            logger.opt(exception=True).debug(f"Portfolio snapshot unavailable: {e}")
            pf_text = "Portfolio: n/a"
        text = f"Health OK. Last errors: {errors} | {src_text} | {pf_text}"
        await update.message.reply_text(escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2)

    def _profile_menu(self):
        existing = getattr(self, "profile_menu", None)
        if existing is not None:
            return existing
        from app.telegram_profile import TelegramProfileMenu

        self.profile_menu = TelegramProfileMenu(self)
        return self.profile_menu

    async def open_profile_menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._is_admin(update, context):
            return
        await self._profile_menu().menu(update, context)

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if await self._is_admin(update, context):
            if await self._profile_menu().consume_text(update, context):
                return
            text = "Please use /start to choose analysis type. 🤖"
            await update.message.reply_text(
                escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2
            )

    def _exchange_service(self):
        return getattr(self.trading_service, "exchange_service", None)

    def _admin_suffix(self) -> str:
        return self.admin_chat_id[-4:] if self.admin_chat_id else ""

    async def _reply(self, update: Update, text: str) -> None:
        try:
            await update.message.reply_text(
                escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2
            )
        except (TimedOut, NetworkError) as exc:
            logger.warning(f"Telegram reply skipped, transport unavailable: {exc}")

    def _llm_client(self):
        client = getattr(self.trading_service, "llm_client", None)
        if client is None:
            return None
        return client if getattr(client, "available", False) else None

    async def _llm_reply(self, update: Update, text: str) -> None:
        await update.message.reply_text(escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2)

    async def explain_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        client = self._llm_client()
        if client is None:
            await self._llm_reply(update, "LLM analysis is disabled.")
            return
        args = context.args or []
        if not args:
            await self._llm_reply(update, "Usage: /explain <signal_id>")
            return
        signal_id = args[0]
        fields = await self._signal_fields(signal_id)
        if not fields:
            await self._llm_reply(update, f"No stored signal fields for {signal_id}.")
            return
        tool = {
            "name": "explain_signal",
            "description": "Explain a stored trading signal from its recorded fields only.",
            "input_schema": {
                "type": "object",
                "properties": {"summary": {"type": "string"}},
                "required": ["summary"],
            },
        }
        system = (
            "You explain a trading signal using only the provided fields. Never add "
            "prices, news, predictions or external facts."
        )
        user_text = f"<signal_fields>{json.dumps(fields, sort_keys=True)}</signal_fields>"
        try:
            response = await asyncio.to_thread(client.call_tool, system, user_text, tool, 1024)
        except Exception as exc:
            logger.opt(exception=True).debug(f"Explain call failed: {exc}")
            response = None
        summary = response.get("summary") if isinstance(response, dict) else None
        if not isinstance(summary, str) or not summary:
            await self._llm_reply(update, "Signal explanation unavailable.")
            return
        await self._llm_reply(update, summary)

    async def _signal_fields(self, signal_id: str) -> dict:
        tracker = getattr(self.trading_service, "signal_tracker", None)
        history = getattr(tracker, "history", None) or {}
        entry = history.get(signal_id)
        if not isinstance(entry, dict):
            return {}
        details = entry.get("details")
        if not isinstance(details, dict):
            return {}
        return {
            "signal_id": signal_id,
            "symbol": details.get("symbol"),
            "timeframe": details.get("timeframe"),
            "signal_type": details.get("signal_type"),
            "confidence": details.get("confidence"),
            "entry": details.get("entry"),
            "stop": details.get("stop"),
            "target": details.get("target"),
            "created_at": details.get("created_at"),
            "candle_time": details.get("candle_time"),
            "outcome": entry.get("outcome"),
        }

    async def ask_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        client = self._llm_client()
        if client is None:
            await self._llm_reply(update, "LLM analysis is disabled.")
            return
        question = " ".join(context.args or []).strip()
        if not question:
            await self._llm_reply(update, "Usage: /ask <question>")
            return
        answer = await self._ask_loop(client, question)
        if not answer:
            await self._llm_reply(update, "No answer available.")
            return
        await self._llm_reply(update, answer)

    async def _ask_loop(self, client, question: str) -> str:
        system = (
            "You answer operator questions about this trading bot. Use the provided "
            "tools to read stored data. Never invent numbers. Never place orders."
        )
        transcript = f"<question>{question}</question>"
        for _ in range(4):
            response = await asyncio.to_thread(
                client.call_tool, system, transcript, _ANY_TOOL, 1024
            )
            if not isinstance(response, dict):
                return ""
            payload = response.get("answer")
            if isinstance(payload, str) and payload:
                return payload
            name = response.get("tool")
            arguments = response.get("arguments")
            if not isinstance(name, str) or not isinstance(arguments, dict):
                return ""
            result = await self._run_ask_tool(name, arguments)
            transcript = (
                f"{transcript}<tool_result>{json.dumps(result, sort_keys=True)}</tool_result>"
            )
        return ""

    async def _run_ask_tool(self, name: str, arguments: dict) -> dict:
        if name == "get_signal":
            signal_id = str(arguments.get("signal_id") or "")
            if not signal_id:
                return {"error": "missing signal_id"}
            return await self._signal_fields(signal_id)
        if name == "get_performance_summary":
            tracker = getattr(self.trading_service, "signal_tracker", None)
            summary = tracker.get_performance_summary() if tracker is not None else {}
            return summary if isinstance(summary, dict) else {}
        if name == "list_open_positions":
            portfolio = getattr(self.trading_service, "portfolio", None)
            positions = getattr(portfolio, "positions", None) or {}
            return {
                "positions": [
                    {
                        "symbol": position.symbol,
                        "side": position.side.value,
                        "quantity": position.quantity,
                        "entry_price": position.entry_price,
                    }
                    for position in positions.values()
                ]
            }
        return {"error": f"unknown tool {name}"}

    async def exchanges_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        try:
            from application.exchange_policy import (
                PROFILE_GENERAL,
                PROFILE_IRAN,
                scope_matches_profile,
            )
            from trading.exchanges.registry import EXCHANGE_REGISTRY
        except ImportError as e:
            logger.opt(exception=True).debug(f"Exchange registry unavailable: {e}")
            await self._reply(update, "Exchange registry unavailable.")
            return
        profile = str(self.config_manager.get("exchange_access_profile", PROFILE_GENERAL))
        enabled = {str(item) for item in self.config_manager.get("exchange_enabled", []) or []}
        lines = [f"Exchange profile: {profile}"]
        for spec in EXCHANGE_REGISTRY:
            allowed = scope_matches_profile(spec.access_scope, profile)
            state = "enabled" if spec.exchange_id in enabled else "disabled"
            scope_note = " (iran users only)" if spec.access_scope != PROFILE_GENERAL else ""
            lines.append(
                f"{spec.display_name} [{spec.exchange_id}]: {spec.status}, "
                f"{state}, {'allowed' if allowed else 'not allowed'}{scope_note}"
            )
        if profile != PROFILE_IRAN:
            lines.append("LBank and Ourbit require the iran profile.")
        await self._reply(update, "\n".join(lines))

    async def exchange_status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        service = self._exchange_service()
        if service is None:
            await self._reply(update, "Exchange execution is not configured.")
            return
        args = context.args or []
        if not args:
            await self._reply(update, "Usage: /exchange_status <client_order_id> [exchange_id]")
            return
        client_order_id = args[0]
        exchange_id = args[1] if len(args) > 1 else ""
        row = None
        try:
            if exchange_id:
                row = await service.order_status(client_order_id, exchange_id)
            else:
                rows = await service.ledger.get_non_terminal()
                row = next(
                    (item for item in rows if item["client_order_id"] == client_order_id), None
                )
        except Exception as e:
            logger.opt(exception=True).debug(f"Exchange status unavailable: {e}")
        if row is None:
            await self._reply(update, f"No live order row for {client_order_id}.")
            return
        text = (
            f"Order {row['client_order_id']} on {row['exchange_id']}: "
            f"{row['status']} ({row['mode']}), filled {row['filled']}, reason {row['reason']}"
        )
        await self._reply(update, text)

    async def exchange_execute_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        service = self._exchange_service()
        if service is None:
            await self._reply(update, "Exchange execution is not configured.")
            return
        args = context.args or []
        if len(args) < 2:
            await self._reply(
                update,
                "Usage: /exchange_execute <exchange_id> <signal_id> [code]",
            )
            return
        exchange_id, signal_id = args[0], args[1]
        confirmation_code = args[2] if len(args) > 2 else ""
        try:
            from strategy.signal_tracker import make_signal_id

            signals = await self.trading_service.run_quick_analysis(["1h"])
        except Exception as e:
            logger.opt(exception=True).debug(f"Signal lookup failed: {e}")
            signals = []
        signal = None
        for candidate in signals:
            candidate_id = make_signal_id(
                candidate.symbol,
                candidate.timeframe,
                candidate.timestamp,
                candidate.signal_type.value,
            )
            if candidate_id == signal_id:
                signal = candidate
                break
        if signal is None:
            await self._reply(update, f"Signal {signal_id} not found.")
            return
        amount, size_reason = await self.trading_service.size_signal(signal)
        price = float(signal.entry_price or 0.0)
        if amount <= 0:
            await self._reply(update, f"Exchange execution refused: {size_reason}")
            return
        mode, gate_reason = await service.preview_gate(exchange_id)
        if mode is None:
            await self._reply(update, f"Exchange execution refused: {gate_reason}")
            return
        if mode == "live" and not confirmation_code:
            code = await service.request_confirmation(exchange_id, signal_id)
            await self._reply(
                update,
                f"Live execution needs a confirmation code: {code} "
                "(valid 60 seconds). Repeat the command with the code.",
            )
            return
        side = "buy" if signal.signal_type.value == "buy" else "sell"
        result = await service.submit_signal(
            exchange_id=exchange_id,
            signal_id=signal_id,
            symbol=signal.symbol,
            side=side,
            amount=amount,
            price=price,
            confirmation_code=confirmation_code,
        )
        text = (
            f"Exchange execution {exchange_id}: ok={result.ok} mode={result.mode} "
            f"status={result.status} reason={result.reason}"
        )
        await self._reply(update, text)

    async def exchange_halt_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        service = self._exchange_service()
        if service is None:
            await self._reply(update, "Exchange execution is not configured.")
            return
        exchange_id = self._exchange_arg(context)
        if exchange_id is _INVALID_EXCHANGE:
            await self._reply(update, "Unknown exchange id. Use /exchange_status to list venues.")
            return
        await service.halt(exchange_id=exchange_id)
        if exchange_id:
            await self._reply(update, f"Exchange {exchange_id} halted. New orders are refused.")
        else:
            await self._reply(update, "All exchanges halted. New orders are refused.")

    async def exchange_resume_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        service = self._exchange_service()
        if service is None:
            await self._reply(update, "Exchange execution is not configured.")
            return
        exchange_id = self._exchange_arg(context)
        if exchange_id is _INVALID_EXCHANGE:
            await self._reply(update, "Unknown exchange id. Use /exchange_status to list venues.")
            return
        await service.resume(exchange_id=exchange_id)
        if exchange_id:
            await self._reply(update, f"Exchange {exchange_id} resumed.")
        else:
            await self._reply(update, "All exchanges resumed.")

    async def exchange_cancel_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        service = self._exchange_service()
        if service is None:
            await self._reply(update, "Exchange execution is not configured.")
            return
        args = context.args or []
        if len(args) < 2:
            await self._reply(update, "Usage: /exchange_cancel <exchange_id> <client_order_id>")
            return
        exchange_id = str(args[0]).strip()
        client_order_id = str(args[1]).strip()
        try:
            result = await service.cancel(exchange_id, client_order_id)
        except Exception as e:
            logger.opt(exception=True).debug(f"Exchange cancel failed: {e}")
            await self._reply(update, "Cancel failed. Check the venue order manually.")
            return
        if result["ok"]:
            await self._reply(
                update,
                f"Cancelled {client_order_id} on {exchange_id}: status={result['status']}",
            )
        else:
            await self._reply(
                update,
                f"Cancel refused for {client_order_id} on {exchange_id}: {result['reason']}",
            )

    def _exchange_arg(self, context: ContextTypes.DEFAULT_TYPE):
        args = context.args or []
        if not args:
            return None
        candidate = str(args[0]).strip()
        try:
            from trading.exchanges.registry import get_spec

            get_spec(candidate)
        except (KeyError, ImportError):
            return _INVALID_EXCHANGE
        return candidate

    async def _is_admin(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
        if not self.admin_chat_id:
            logger.error("Admin chat ID is not configured!")
            return False

        chat_id = None
        if update.effective_chat:
            chat_id = update.effective_chat.id

        incoming_chat_id = str(chat_id).strip()
        if hmac.compare_digest(incoming_chat_id, self.admin_chat_id):
            logger.debug(f"Admin access granted for chat ID ending in {incoming_chat_id[-4:]}")
            return True

        logger.warning(
            f"Unauthorized access attempt from chat ID ending in {incoming_chat_id[-4:]}"
        )
        if chat_id:
            await context.bot.send_message(chat_id, "You are not authorized to use this bot.")
        return False

    async def run_scheduled_analysis(self):
        logger.info("Running scheduled analysis for all symbols...")
        signals = await self.trading_service.run_analysis_for_all_symbols()
        from common.quiet_hours import automatic_signals_allowed

        if not automatic_signals_allowed(datetime.now(UTC), self.config_manager.config):
            logger.info("Scheduled signal broadcast skipped (quiet hours or mute).")
            return
        await self.send_signals_to_telegram(
            signals,
            self.admin_chat_id,
            "Scheduled analysis completed. ⏰",
            self._no_signals_text("No new signals found from scheduled analysis. 🤷"),
        )

    def _digest_text(
        self, open_positions: int, counts: dict[str, int], config_manager: Any = None
    ) -> str:
        from app.daily_digest import build_digest_text

        return build_digest_text(
            open_positions,
            counts,
            profile_language(config_manager or self.config_manager),
        )

    async def _load_digest_counts(self, now_utc: datetime) -> tuple[int, dict[str, int]]:
        from datetime import timedelta

        from app.daily_digest import count_outcomes

        ledger = getattr(self.trading_service, "performance_ledger", None)
        counts = {"target": 0, "stop": 0, "expired": 0}
        open_positions = 0
        if ledger is not None:
            try:
                records = await ledger.load_resolutions(now_utc - timedelta(hours=24), now_utc)
                counts = count_outcomes(records)
                open_positions = len(await ledger.load_open_positions())
            except Exception as exc:
                logger.debug(f"Digest ledger load failed: {exc}")
        return open_positions, counts

    async def digest_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        open_positions, counts = await self._load_digest_counts(datetime.now(UTC))
        text = self._digest_text(open_positions, counts)
        await update.message.reply_text(escape_markdown_v2(text), parse_mode=ParseMode.MARKDOWN_V2)

    async def validation_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        lang = profile_language(self.config_manager)
        if self.validation_status_port is None:
            await update.message.reply_text(
                escape_markdown_v2(bot_t(lang, "unavailable")),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return
        status = await self.validation_status_port.latest()
        if status is None:
            lines = [bot_t(lang, "no_trials")]
        else:
            lines = [
                bot_t(
                    lang,
                    "validation_line",
                    study=status.study_id,
                    trials=status.trials,
                    best=format_optional(status.best_value, format_ratio),
                )
            ]
            if status.deflated_sharpe is not None or status.pbo is not None:
                lines.append(
                    bot_t(
                        lang,
                        "validation_stats_line",
                        dsr=format_optional(status.deflated_sharpe, format_ratio),
                        pbo=format_optional(status.pbo, format_ratio),
                    )
                )
        escaped_lines = [escape_markdown_v2(line) for line in lines]
        for chunk in paginate_lines(escaped_lines):
            await update.message.reply_text(chunk, parse_mode=ParseMode.MARKDOWN_V2)

    async def events_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not await self._is_admin(update, context):
            return
        lang = profile_language(self.config_manager)
        if not self.config_manager.get("llm_enabled", False):
            await update.message.reply_text(
                escape_markdown_v2(bot_t(lang, "events_disabled")),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return
        args = list(getattr(context, "args", []) or [])
        severity = None
        if args:
            try:
                severity = int(args[0])
            except (TypeError, ValueError):
                severity = -1
            if severity < 1 or severity > 5:
                await update.message.reply_text(
                    escape_markdown_v2(bot_t(lang, "invalid_severity")),
                    parse_mode=ParseMode.MARKDOWN_V2,
                )
                return
        if self.event_feed_port is None:
            await update.message.reply_text(
                escape_markdown_v2(bot_t(lang, "unavailable")),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            return
        rows = await self.event_feed_port.recent(10, severity)
        if rows:
            lines = [
                bot_t(
                    lang,
                    "events_line",
                    severity=row.severity,
                    symbol=row.symbol,
                    event_type=row.event_type,
                    direction=row.direction,
                )
                for row in rows
            ]
        else:
            lines = [bot_t(lang, "no_events")]
        veto_map = self.event_feed_port.veto_map()
        if veto_map:
            lines.append(bot_t(lang, "veto_header"))
            lines.extend(
                bot_t(lang, "veto_line", symbol=symbol, reason=veto_map[symbol])
                for symbol in sorted(veto_map)
            )
        escaped_lines = [escape_markdown_v2(line) for line in lines]
        for chunk in paginate_lines(escaped_lines):
            await update.message.reply_text(chunk, parse_mode=ParseMode.MARKDOWN_V2)

    async def maybe_send_daily_digest(self, now_utc: datetime, config_manager: Any) -> None:
        from zoneinfo import ZoneInfo

        from common.quiet_hours import automatic_signals_allowed

        config = config_manager.config if hasattr(config_manager, "config") else config_manager
        hour = int(config.get("daily_digest_hour", -1) or -1)
        if hour < 0:
            return
        zone_name = str(config.get("quiet_hours_timezone", "UTC") or "UTC")
        try:
            zone = ZoneInfo(zone_name)
        except Exception:
            zone = ZoneInfo("UTC")
        local = now_utc.astimezone(zone)
        if local.hour != hour:
            return
        today = local.date().isoformat()
        if self._digest_sent_for == today:
            return
        if not automatic_signals_allowed(now_utc, config):
            return
        open_positions, counts = await self._load_digest_counts(now_utc)
        text = self._digest_text(open_positions, counts, config_manager)
        if await self._send_message_with_retry(self.admin_chat_id, text):
            self._digest_sent_for = today

    def _current_source_health(self) -> dict[str, str] | None:
        try:
            port = getattr(self, "source_health_port", None)
            if port is not None:
                snapshot = port.snapshot()
            else:
                snapshot = self.trading_service.market_data_provider.source_health.snapshot()
        except Exception as exc:
            logger.opt(exception=True).debug(f"Source health snapshot unavailable: {exc}")
            return None
        current: dict[str, str] = {}
        for name, value in dict(snapshot).items():
            if isinstance(value, dict):
                if not (value.get("success") or value.get("fail")):
                    current[str(name)] = "untested"
                else:
                    current[str(name)] = "healthy" if value.get("ok", True) else "degraded"
            elif str(value) in ("healthy", "degraded", "untested"):
                current[str(name)] = str(value)
            elif value:
                current[str(name)] = "healthy"
            else:
                current[str(name)] = "degraded"
        return current

    async def maybe_send_source_health_alerts(self, now_utc: datetime, config_manager: Any) -> None:
        from application.source_health_alerts import evaluate_source_health_alerts
        from common.quiet_hours import automatic_signals_allowed

        config = _notification_config(config_manager)
        if not bool(config.get("source_health_alerts_enabled", False)):
            return
        if not automatic_signals_allowed(now_utc, config):
            return
        current = self._current_source_health()
        if current is None:
            return
        previous = getattr(self, "_source_health_previous", None) or {}
        last_alert_at = getattr(self, "_source_health_last_alert_at", None) or {}
        alerts, updated = evaluate_source_health_alerts(
            previous,
            current,
            last_alert_at,
            now_utc,
            min_interval_minutes=float(
                config.get("source_health_alert_min_interval_minutes", 30) or 30
            ),
            enabled=True,
        )
        if not alerts:
            if not previous or not _source_health_transition_pending(previous, current):
                self._source_health_previous = dict(current)
                self._source_health_last_alert_at = dict(updated)
            return
        for text in alerts:
            if not await self._send_message_with_retry(self.admin_chat_id, text):
                logger.warning(f"Source health alert not delivered; retrying next tick: {text}")
                return
        self._source_health_previous = dict(current)
        self._source_health_last_alert_at = dict(updated)

    async def maybe_send_weekly_report(self, now_utc: datetime, config_manager: Any) -> None:
        from application.weekly_report import build_weekly_report_text
        from common.quiet_hours import automatic_signals_allowed

        config = _notification_config(config_manager)
        if not bool(config.get("weekly_report_enabled", False)):
            return
        if not automatic_signals_allowed(now_utc, config):
            return
        state_path = Path(
            str(
                config.get("weekly_report_state_path", "runs/weekly_report_sent.json")
                or "runs/weekly_report_sent.json"
            )
        )
        iso = now_utc.isocalendar()
        week_key = f"{iso.year}-W{iso.week:02d}"
        if _read_weekly_report_state(state_path) == week_key:
            return
        report = await self.trading_service.build_performance_report(now_utc)
        text = build_weekly_report_text(report, enabled=True)
        if text is None:
            return
        if await self._send_message_with_retry(self.admin_chat_id, text):
            if not _write_weekly_report_state(state_path, week_key):
                logger.warning(
                    "Weekly report sent but its week state was not persisted; "
                    "it may be resent on the next tick."
                )

    async def _send_message_with_retry(self, chat_id: str, text: str, **kwargs) -> bool:
        delay = 1.0
        for attempt in range(1, TELEGRAM_SEND_ATTEMPTS + 1):
            try:
                await self.application.bot.send_message(chat_id=chat_id, text=text, **kwargs)
                return True
            except RetryAfter as exc:
                wait = float(exc.retry_after) + 1.0
                logger.warning(
                    f"Telegram rate limited (attempt {attempt}/{TELEGRAM_SEND_ATTEMPTS}); "
                    f"retrying in {wait:.0f}s."
                )
                await asyncio.sleep(wait)
            except (TimedOut, NetworkError) as exc:
                logger.warning(f"Telegram transport error (attempt {attempt}): {exc}")
                if attempt < TELEGRAM_SEND_ATTEMPTS:
                    await asyncio.sleep(delay)
                    delay *= 2
        logger.error(
            f"Telegram send to chat ending in {chat_id[-4:]} failed "
            f"after {TELEGRAM_SEND_ATTEMPTS} attempts."
        )
        return False

    async def send_signals_to_telegram(
        self,
        signals: list[TradingSignal],
        chat_id: str,
        summary_text: str,
        no_signals_text: str,
    ):
        if not chat_id:
            logger.warning("Telegram chat ID not configured.")
            return

        if signals:
            summary = f"{summary_text} Found {len(signals)} signal(s). 🎯"
            await self._send_message_with_retry(
                chat_id,
                escape_markdown_v2(summary),
                parse_mode=ParseMode.MARKDOWN_V2,
            )
            for signal in signals:
                messages = self.format_signal_message(signal)
                for message in messages:
                    sent = await self._send_message_with_retry(
                        chat_id, message, parse_mode=ParseMode.MARKDOWN_V2
                    )
                    if not sent:
                        logger.error("Failed to send signal message after retries.")
                        continue
                    await asyncio.sleep(0.5)
        else:
            await self._send_message_with_retry(
                chat_id,
                escape_markdown_v2(no_signals_text),
                parse_mode=ParseMode.MARKDOWN_V2,
            )

    def format_signal_message(self, signal: TradingSignal) -> list[str]:
        messages = []

        signal_type_str = signal.signal_type.value.upper()
        signal_emoji = "📈" if signal_type_str == "BUY" else "📉"
        signal_type = escape_markdown_v2(f"{signal_emoji} {signal_type_str}")
        symbol = escape_markdown_v2(signal.symbol)
        timeframe = escape_markdown_v2(signal.timeframe)

        header = "*═══════════════════════*\n"
        header += f"*{signal_type} SIGNAL*\n"
        header += f"*{symbol} • {timeframe}*\n"
        header += "*═══════════════════════*"

        confidence_score_str = escape_code_span(format_ratio(signal.confidence_score))
        entry_price_str = escape_code_span(format_price(signal.entry_price))
        exit_price_str = escape_code_span(format_price(signal.exit_price))
        stop_loss_str = escape_code_span(format_price(signal.stop_loss))
        risk_reward_ratio_str = escape_code_span(format_ratio(signal.risk_reward_ratio))
        predicted_profit_str = escape_code_span(format_ratio(signal.predicted_profit))

        main_info = (
            f"\n\n📅 *Date:* `{datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S')}`\n"
            f"🎯 *Confidence:* `{confidence_score_str}%`\n"
            f"➡️ *Entry:* `{entry_price_str}`\n"
            f"✅ *Take Profit:* `{exit_price_str}`\n"
            f"🛑 *Stop Loss:* `{stop_loss_str}`\n"
            f"⚖️ *Risk/Reward:* `{risk_reward_ratio_str}`\n"
            f"💰 *Predicted Profit:* `{predicted_profit_str}`"
        )

        try:
            ml_conf = getattr(signal, "ml_confidence", None)
            if ml_conf is not None:
                ml_pct = float(ml_conf)
                if ml_pct <= 1.0:
                    ml_pct *= 100.0
                ml_str = escape_code_span(format_one_decimal(ml_pct))
                main_info += f"\n🤖 *Heuristic Confidence:* `{ml_str}%`"
        except (TypeError, ValueError):
            pass

        messages.append(header + main_info)

        ctx = signal.market_context
        trend = escape_code_span(str(ctx.get("trend", "N/A")))
        trend_strength = escape_markdown_v2(str(ctx.get("trend_strength", "N/A")))
        condition = escape_code_span(str(ctx.get("market_condition", "N/A")))
        volatility_str = escape_code_span(format_ratio(ctx.get("volatility", 0)))
        support_str = escape_code_span(
            format_price(ctx.get("support_levels", [0])[0]) if ctx.get("support_levels") else "N/A"
        )
        resistance_str = escape_code_span(
            format_price(ctx.get("resistance_levels", [0])[0])
            if ctx.get("resistance_levels")
            else "N/A"
        )

        market_info = (
            f"*📊 MARKET CONTEXT*\n"
            f"├ 📈 Trend: `{trend}` \\({trend_strength}\\)\n"
            f"├ 🔄 Condition: `{condition}`\n"
            f"├ 💨 Volatility: `{volatility_str}%`\n"
            f"├ 🟢 Support: `{support_str}`\n"
            f"└ 🔴 Resistance: `{resistance_str}`"
        )

        if signal.volume_analysis:
            vol_ratio = signal.volume_analysis.get("volume_ratio", 1.0)
            vol_ratio_str = escape_code_span(format_ratio(vol_ratio))
            vol_emoji = "📊" if vol_ratio > 1.2 else "📉"
            market_info += f"\n{vol_emoji} *Volume Ratio:* `{vol_ratio_str}x`"

        messages.append(market_info)

        if signal.derivatives_analysis:
            deriv = signal.derivatives_analysis
            deriv_info = "*🔮 DERIVATIVES DATA*\n"

            if deriv.funding_rate is not None:
                fr_str = escape_code_span(format_six_decimals(deriv.funding_rate))
                fr_emoji = "🟢" if deriv.funding_rate < 0 else "🔴"
                deriv_info += f"├ {fr_emoji} Funding Rate: `{fr_str}`\n"

            if deriv.open_interest is not None:
                oi_str = escape_code_span(format_grouped_whole(deriv.open_interest))
                deriv_info += f"├ 💼 Open Interest: `{oi_str}`\n"

            if deriv.taker_long_short_ratio is not None:
                ratio_str = escape_code_span(format_ratio(deriv.taker_long_short_ratio))
                ratio_emoji = "🟢" if deriv.taker_long_short_ratio > 1 else "🔴"
                deriv_info += f"├ {ratio_emoji} Taker L/S Ratio: `{ratio_str}`\n"

            if deriv.binance_futures_data:
                bfd = deriv.binance_futures_data
                if bfd.top_trader_long_short_ratio_accounts is not None:
                    tt_acc_str = escape_code_span(
                        format_ratio(bfd.top_trader_long_short_ratio_accounts)
                    )
                    deriv_info += f"├ 👥 Top Trader Accounts: `{tt_acc_str}`\n"

                if bfd.top_trader_long_short_ratio_positions is not None:
                    tt_pos_str = escape_code_span(
                        format_ratio(bfd.top_trader_long_short_ratio_positions)
                    )
                    deriv_info += f"└ 📊 Top Trader Positions: `{tt_pos_str}`\n"

            if len(deriv_info) > len("*🔮 DERIVATIVES DATA*\n"):
                messages.append(deriv_info.rstrip("\n"))

        if signal.fundamental_analysis:
            fund = signal.fundamental_analysis
            fund_info = "*💎 FUNDAMENTAL DATA*\n"

            if fund.market_cap > 0:
                mcap_str = escape_code_span(format_grouped_whole(fund.market_cap))
                fund_info += f"├ 💰 Market Cap: `${mcap_str}`\n"

            if fund.total_volume > 0:
                vol_str = escape_code_span(format_grouped_whole(fund.total_volume))
                fund_info += f"├ 📊 24h Volume: `${vol_str}`\n"

            if fund.developer_score > 0:
                dev_str = escape_code_span(format_one_decimal(fund.developer_score))
                fund_info += f"├ 👨‍💻 Developer Score: `{dev_str}`\n"

            if fund.community_score > 0:
                comm_str = escape_code_span(format_whole(fund.community_score))
                fund_info += f"└ 👥 Community Score: `{comm_str}`\n"

            if len(fund_info) > len("*💎 FUNDAMENTAL DATA*\n"):
                messages.append(fund_info.rstrip("\n"))

        if signal.order_book:
            ob = signal.order_book
            ob_info = "*📖 ORDER BOOK*\n"

            if ob.bid_ask_spread is not None:
                spread_str = escape_code_span(format_price(ob.bid_ask_spread))
                ob_info += f"├ 📏 Spread: `{spread_str}`\n"

            if ob.total_bid_volume is not None:
                bid_vol_str = escape_code_span(format_grouped_ratio(ob.total_bid_volume))
                ob_info += f"├ 🟢 Total Bids: `{bid_vol_str}`\n"

            if ob.total_ask_volume is not None:
                ask_vol_str = escape_code_span(format_grouped_ratio(ob.total_ask_volume))
                ob_info += f"└ 🔴 Total Asks: `{ask_vol_str}`\n"

            if len(ob_info) > len("*📖 ORDER BOOK*\n"):
                messages.append(ob_info.rstrip("\n"))

        if signal.macro_data:
            macro = signal.macro_data
            macro_info = "*🌍 MACRO ECONOMICS*\n"

            if macro.cpi is not None:
                cpi_str = escape_code_span(format_ratio(macro.cpi))
                macro_info += f"├ 📊 CPI: `{cpi_str}%`\n"

            if macro.fed_rate is not None:
                fed_str = escape_code_span(format_ratio(macro.fed_rate))
                macro_info += f"├ 🏦 Fed Rate: `{fed_str}%`\n"

            if macro.treasury_yield_10y is not None:
                treasury_str = escape_code_span(format_ratio(macro.treasury_yield_10y))
                macro_info += f"├ 💵 10Y Treasury: `{treasury_str}%`\n"

            if macro.gdp is not None:
                gdp_str = escape_code_span(format_ratio(macro.gdp))
                macro_info += f"├ 📈 GDP: `{gdp_str}%`\n"

            if macro.unemployment is not None:
                unemp_str = escape_code_span(format_ratio(macro.unemployment))
                macro_info += f"└ 👔 Unemployment: `{unemp_str}%`\n"

            if len(macro_info) > len("*🌍 MACRO ECONOMICS*\n"):
                messages.append(macro_info.rstrip("\n"))

        if signal.trending_data and signal.trending_data.coingecko_trending:
            trending_coins = signal.trending_data.coingecko_trending[:5]
            trending_str = ", ".join([escape_code_span(c) for c in trending_coins])
            trending_info = f"*🔥 TRENDING COINS*\n`{trending_str}`"
            messages.append(trending_info)

        if signal.dynamic_levels:
            levels = signal.dynamic_levels

            prim_entry = escape_code_span(format_price(levels.get("primary_entry", 0)))
            sec_entry = escape_code_span(format_price(levels.get("secondary_entry", 0)))
            prim_exit = escape_code_span(format_price(levels.get("primary_exit", 0)))
            sec_exit = escape_code_span(format_price(levels.get("secondary_exit", 0)))
            t_stop = escape_code_span(format_price(levels.get("tight_stop", 0)))
            w_stop = escape_code_span(format_price(levels.get("wide_stop", 0)))
            breakeven = escape_code_span(format_price(levels.get("breakeven_point", 0)))
            levels_info = (
                f"*🎯 DYNAMIC LEVELS*\n"
                f"├ 🟢 Primary Entry: `{prim_entry}`\n"
                f"├ 🟡 Secondary Entry: `{sec_entry}`\n"
                f"├ 🎯 Primary Exit: `{prim_exit}`\n"
                f"├ 🎯 Secondary Exit: `{sec_exit}`\n"
                f"├ 🛑 Tight Stop: `{t_stop}`\n"
                f"├ 🛑 Wide Stop: `{w_stop}`\n"
                f"└ ⚖️ Breakeven: `{breakeven}`"
            )
            messages.append(levels_info)

        top_reasons = signal.reasons[:8] if len(signal.reasons) > 8 else signal.reasons
        reasons_list = []
        for r in top_reasons:
            try:
                parts = r.split("(Score:")
                reason_text = parts[0].strip()
                if len(parts) > 1:
                    score_part = parts[1].replace(")", "").strip()
                    score_value = float(score_part)

                    if score_value > 0:
                        emoji = "✅"
                    elif score_value < 0:
                        emoji = "❌"
                    else:
                        emoji = "➖"

                    escaped_reason = escape_markdown_v2(
                        f"{reason_text} (Score: {format_ratio(score_value)})"
                    )
                    reasons_list.append(f"{emoji} {escaped_reason}")
                else:
                    reasons_list.append(f"• {escape_markdown_v2(r)}")
            except Exception as e:
                logger.opt(exception=True).debug(f"Reason formatting skipped: {e}")
                reasons_list.append(f"• {escape_markdown_v2(r)}")

        reasons_text = "\n*🧠 KEY ANALYSIS FACTORS*\n" + "\n".join(reasons_list)
        messages.append(reasons_text)

        footer = (
            "\n*═══════════════════════*\n"
            "🤖 *Powered by AI Trading Bot*\n"
            "⚠️ *Risk Warning:* Trading involves risk\\. Always use proper risk management\\."
        )
        messages.append(footer)

        return messages
