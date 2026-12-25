import asyncio
import os
import signal
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telegram.error import NetworkError, RetryAfter, TimedOut

from analysis.event_extractor import extract_events_from_news
from app.telegram_bot import TelegramBotHandler, TelegramOutcomeNotifier
from application.outcome_policy import NotificationPolicy, PolicyError, build_policy
from common.constants import TIME_FRAMES
from common.quiet_hours import is_muted
from config.logger import logger
from config.settings import ConfigManager, SecretsManager
from services.outcome_dispatch import dispatch_outcomes
from services.trading_service import TradingService
from utils.resource_manager import ResourceManager
from utils.scheduler_store import SchedulerStore

_TRANSIENT_TELEGRAM_ERRORS = (TimedOut, NetworkError)


class MainApp:
    def __init__(self):
        self.shutdown_event = asyncio.Event()
        self.resource_manager: ResourceManager | None = None
        self.trading_service: TradingService | None = None
        self.bot_handler: TelegramBotHandler | None = None
        self.background_tasks_manager = None
        self.scheduler_store = None
        self._instance_lock = None
        self._instance_lock_path: Path | None = None

    def _acquire_instance_lock(self):
        lock_path = Path("runs") / "bot_instance.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        handle = lock_path.open("a+", encoding="utf-8")
        try:
            handle.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return None
        handle.truncate()
        handle.write(str(os.getpid()))
        handle.flush()
        self._instance_lock = handle
        self._instance_lock_path = lock_path
        return handle

    def _release_instance_lock(self) -> None:
        handle = getattr(self, "_instance_lock", None)
        if handle is None:
            return
        self._instance_lock = None
        try:
            handle.close()
        except OSError:
            pass
        lock_path = getattr(self, "_instance_lock_path", None)
        if lock_path is not None:
            try:
                lock_path.unlink(missing_ok=True)
            except OSError:
                pass

    def _handle_shutdown(self, sig, frame):
        if not self.shutdown_event.is_set():
            logger.info(f"Shutdown signal {sig} received. Initiating graceful shutdown...")
            self.shutdown_event.set()

    def _check_salt_refusal(self) -> None:
        if getattr(SecretsManager, "ENCRYPTOR_SALT_REFUSED", False):
            logger.error(
                "Encryption salt is missing at secret.salt and encrypted secrets exist; "
                "refusing to start. Restore the original salt."
            )
            raise SystemExit(2)

    def _check_startup_dependencies(self, config_manager) -> None:
        self._check_salt_refusal()
        meta_mode = str(config_manager.get("meta_label_mode", "off") or "off").strip().lower()
        if meta_mode in ("shadow", "enforce") and not config_manager.get(
            "feature_store_enabled", False
        ):
            logger.error(
                "meta_label_mode is shadow/enforce but feature_store_enabled is false; "
                "refusing to start without the feature store. "
                "Enable feature_store_enabled or set meta_label_mode=off."
            )
            raise SystemExit(2)
        gate_mode = str(config_manager.get("validation_gate_mode", "off") or "off").strip().lower()
        if gate_mode == "enforce":
            logger.error(
                "validation_gate_mode=enforce is not supported: "
                "owner acceptance pending (ADR-0018); refusing to start. "
                "Set validation_gate_mode=off."
            )
            raise SystemExit(2)
        if gate_mode == "shadow":
            logger.warning(
                "validation_gate_mode=shadow: gate evaluated for training promotion; "
                "no effect on live signals."
            )
        veto_mode = str(config_manager.get("event_veto_mode", "off") or "off").strip().lower()
        if veto_mode in ("shadow", "enforce"):
            if not config_manager.get("llm_enabled", False):
                logger.warning(
                    "event veto mode is shadow/enforce but llm_enabled is false; "
                    "the veto cannot run without the LLM client."
                )
            if not config_manager.get("event_extraction_enabled", False):
                logger.warning(
                    "event veto mode is shadow/enforce but event_extraction_enabled is false; "
                    "scheduled extraction will not populate the veto store."
                )
        regime_mode = (
            str(config_manager.get("regime_mode", "heuristic") or "heuristic").strip().lower()
        )
        if regime_mode in ("hmm", "hmm_shadow"):
            regime = getattr(self.trading_service, "regime_model", None)
            symbols = config_manager.get("symbols", []) or []
            timeframes = config_manager.get("timeframes", []) or []
            has_any = False
            if regime is not None:
                for symbol in symbols:
                    for timeframe in timeframes:
                        if regime.has_artifact(str(symbol), str(timeframe)):
                            has_any = True
                            break
                    if has_any:
                        break
            if not has_any:
                logger.warning(
                    "regime_mode is hmm/hmm_shadow but no regime artifact exists for any "
                    "configured symbol/timeframe; HMM states will be unavailable."
                )

    async def _start_telegram_with_retry(self, attempts: int = 4, base_delay: float = 3.0) -> None:
        application = self.bot_handler.application
        delay = base_delay
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                await application.initialize()
                await application.start()
                await application.updater.start_polling()
                return
            except RetryAfter as exc:
                wait = float(exc.retry_after) if exc.retry_after else delay
                logger.warning(
                    f"Telegram rate limited during startup; retrying in {wait:.0f}s "
                    f"(attempt {attempt}/{attempts})."
                )
                await asyncio.sleep(wait)
                continue
            except _TRANSIENT_TELEGRAM_ERRORS as exc:
                last_error = exc
                if attempt == attempts:
                    break
                logger.warning(
                    f"Telegram startup attempt {attempt}/{attempts} failed ({exc}); "
                    f"retrying in {delay:.0f}s."
                )
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60.0)
                continue
        raise RuntimeError(f"Telegram bot could not start after {attempts} attempts: {last_error}")

    @staticmethod
    def _parse_schedule_hour(value) -> float:
        try:
            text = str(value).strip()
            if text.startswith("*/"):
                hours = float(text[2:])
            else:
                hours = float(text)
            if hours <= 0:
                raise ValueError
            return hours * 3600.0
        except (TypeError, ValueError):
            logger.warning(f"Invalid schedule_hour={value!r}, falling back to 1 hour.")
            return 3600.0

    async def _scheduled_analysis_loop(self, config_manager):
        interval = self._parse_schedule_hour(config_manager.get("schedule_hour", "*/1"))
        logger.info(f"Scheduled analysis enabled every {interval / 3600:.2f}h.")
        first_iteration = True
        while not self.shutdown_event.is_set():
            if not first_iteration:
                try:
                    await asyncio.wait_for(self.shutdown_event.wait(), timeout=interval)
                except TimeoutError:
                    pass
            first_iteration = False
            if self.shutdown_event.is_set():
                break
            now = datetime.now(UTC)
            if not await self.scheduler_store.is_due("scheduled_analysis", now, interval):
                continue
            started = datetime.now(UTC)
            try:
                await self.bot_handler.run_scheduled_analysis()
            except Exception as e:
                await self.scheduler_store.record(
                    "scheduled_analysis", now, started, datetime.now(UTC), "failed", str(e)
                )
                logger.opt(exception=True).error(f"Scheduled analysis failed: {e}")
            else:
                await self.scheduler_store.record(
                    "scheduled_analysis",
                    now,
                    started,
                    datetime.now(UTC),
                    "success",
                )
            try:
                await self.bot_handler.maybe_send_daily_digest(datetime.now(UTC), config_manager)
            except Exception as exc:
                logger.opt(exception=True).error(f"Daily digest tick failed: {exc}")
            try:
                await self.bot_handler.maybe_send_source_health_alerts(
                    datetime.now(UTC), config_manager
                )
            except Exception as exc:
                logger.opt(exception=True).error(f"Source health alert tick failed: {exc}")
            try:
                await self.bot_handler.maybe_send_weekly_report(datetime.now(UTC), config_manager)
            except Exception as exc:
                logger.opt(exception=True).error(f"Weekly report tick failed: {exc}")

    async def _event_extraction_loop(self, config_manager):
        if not config_manager.get("event_extraction_enabled", False) or not config_manager.get(
            "llm_enabled", False
        ):
            return
        minutes = int(config_manager.get("event_extraction_interval_minutes", 60) or 60)
        if minutes < 5:
            logger.warning(
                f"event_extraction_interval_minutes={minutes} is below the minimum 5; using 5."
            )
            minutes = 5
        interval = minutes * 60.0
        logger.info(f"Event extraction enabled every {minutes:.0f}m.")
        client = getattr(self.trading_service, "llm_client", None)
        if client is None:
            from analysis.llm_client import LlmClient

            client = LlmClient(SecretsManager(), config_manager)
        first_iteration = True
        while not self.shutdown_event.is_set():
            if not first_iteration:
                try:
                    await asyncio.wait_for(self.shutdown_event.wait(), timeout=interval)
                except TimeoutError:
                    pass
            first_iteration = False
            if self.shutdown_event.is_set():
                break
            now = datetime.now(UTC)
            if not await self.scheduler_store.is_due("event_extraction", now, interval):
                continue
            started = datetime.now(UTC)
            try:
                provider = getattr(self, "market_data_provider", None) or getattr(
                    self.trading_service, "market_data_provider", None
                )
                fetcher = getattr(provider, "news_fetcher", None)
                currencies = [
                    str(item).upper()
                    for item in (
                        config_manager.get("event_extraction_currencies", ["BTC", "ETH"]) or []
                    )
                ]
                store_path = getattr(
                    getattr(self.trading_service, "event_veto", None), "path", "runs/llm_events.db"
                )
                stored, fetched = await extract_events_from_news(
                    config_manager,
                    client,
                    fetcher,
                    store_path,
                    currencies,
                    "news",
                    [str(symbol) for symbol in (config_manager.get("symbols", []) or [])],
                )
                logger.info(f"Event extraction stored {stored} event(s) from {fetched} item(s).")
            except Exception as exc:
                await self.scheduler_store.record(
                    "event_extraction", now, started, datetime.now(UTC), "failed", str(exc)
                )
                logger.opt(exception=True).error(f"Event extraction failed: {exc}")
            else:
                await self.scheduler_store.record(
                    "event_extraction", now, started, datetime.now(UTC), "success"
                )

    def _load_outcome_policy(self, config_manager) -> NotificationPolicy:
        try:
            return build_policy(config_manager.config, frozenset(TIME_FRAMES))
        except PolicyError as exc:
            logger.error(f"Outcome notifications disabled: {exc}")
        except Exception as exc:
            logger.opt(exception=True).error(f"Outcome notifications disabled: {exc}")
        return build_policy({"outcome_notifications_mode": "off"}, frozenset(TIME_FRAMES))

    async def _outcome_watch_loop(self, policy: NotificationPolicy, config_manager: Any) -> None:
        while not self.shutdown_event.is_set():
            try:
                await asyncio.wait_for(
                    self.shutdown_event.wait(), timeout=policy.watch_interval.total_seconds()
                )
            except TimeoutError:
                pass
            if self.shutdown_event.is_set():
                break
            started = datetime.now(UTC)
            status, error = "success", None
            try:
                notifier = (
                    None
                    if policy.mode == "shadow"
                    else TelegramOutcomeNotifier(
                        self.bot_handler.application.bot,
                        self.bot_handler.admin_chat_id,
                        is_muted=lambda: is_muted(
                            datetime.now(UTC),
                            config_manager.config.get("notifications_muted_until", ""),
                        ),
                    )
                )
                await self.trading_service.watch_outcomes(policy, started)
                await dispatch_outcomes(
                    self.trading_service.signal_tracker, notifier, policy, started
                )
            except Exception as exc:
                status, error = "failed", str(exc)
                logger.opt(exception=True).error(f"Outcome watch tick failed: {exc}")
            await self.scheduler_store.record(
                "outcome_watch", started, started, datetime.now(UTC), status, error
            )

    async def _exchange_reconcile_loop(self, interval_seconds: float | None = None) -> None:
        service = getattr(self.trading_service, "exchange_service", None)
        if service is None:
            logger.debug("Exchange reconcile loop not started: no exchange service.")
            return
        settings = getattr(self, "exchange_settings", None)
        if settings is None:
            logger.warning(
                "Exchange reconcile loop stopped: exchange settings were not loaded at startup."
            )
            return
        configured = (
            float(settings.reconcile_interval_seconds)
            if interval_seconds is None
            else float(interval_seconds)
        )
        interval = max(0.01, configured)
        while not self.shutdown_event.is_set():
            try:
                await asyncio.wait_for(self.shutdown_event.wait(), timeout=interval)
            except TimeoutError:
                pass
            if self.shutdown_event.is_set():
                break
            try:
                changed = await service.reconcile()
                if changed:
                    logger.info(f"Exchange reconciliation updated {len(changed)} order(s).")
            except Exception as exc:
                logger.opt(exception=True).error(f"Exchange reconciliation tick failed: {exc}")

    async def _orderbook_recorder_loop(self, config_manager) -> None:
        recorder = getattr(self.trading_service, "orderbook_recorder", None)
        if recorder is None:
            from trading.orderbook_recorder import OrderbookRecorder

            recorder = OrderbookRecorder(self.market_data_provider, config_manager)
        while not self.shutdown_event.is_set():
            try:
                await recorder.snapshot_once()
            except Exception as exc:
                logger.opt(exception=True).error(f"Order book recorder tick failed: {exc}")
            interval = float(config_manager.get("orderbook_snapshot_interval_seconds", 300))
            try:
                await asyncio.wait_for(self.shutdown_event.wait(), timeout=interval)
            except TimeoutError:
                pass
            if self.shutdown_event.is_set():
                break
        recorder.close()

    async def _paper_resolution_loop(self, config_manager) -> None:
        interval = float(config_manager.get("outcome_watch_interval_minutes", 15)) * 60.0
        while not self.shutdown_event.is_set():
            try:
                await asyncio.wait_for(self.shutdown_event.wait(), timeout=interval)
            except TimeoutError:
                pass
            if self.shutdown_event.is_set():
                break
            try:
                await self.trading_service.resolve_open_paper_positions(datetime.now(UTC))
            except Exception as exc:
                logger.opt(exception=True).error(f"Paper resolution tick failed: {exc}")

    async def run(self):
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)

        if self._acquire_instance_lock() is None:
            logger.error(
                "Another YujTrade instance is already running "
                "(runs/bot_instance.lock is held); refusing to start a second "
                "Telegram polling instance."
            )
            raise SystemExit(2)

        try:
            logger.info("Initializing application components...")
            self._check_salt_refusal()

            from services.trading_service import create_trading_stack

            (
                config_manager,
                self.resource_manager,
                self.market_data_provider,
                self.trading_service,
            ) = await create_trading_stack()
            from common.metrics import init_sentry, start_metrics_server

            start_metrics_server(
                enabled=bool(config_manager.get("metrics_enabled", False)),
                port=int(config_manager.get("METRICS_PORT", 9108)),
            )
            init_sentry(str(SecretsManager.SENTRY_DSN or ""))
            self._check_startup_dependencies(config_manager)
            logger.info(f"YujTrade v{config_manager.get('app_version', '?')} initialized.")

            policy = self._load_outcome_policy(config_manager)
            if (
                config_manager.get("enable_scheduled_analysis", False)
                or policy.enabled
                or config_manager.get("event_extraction_enabled", False)
            ):
                self.scheduler_store = SchedulerStore(
                    config_manager.get("scheduler_db_path", "runs/scheduler.db")
                )

            bot_token = SecretsManager.TELEGRAM_BOT_TOKEN
            if not bot_token:
                logger.error("TELEGRAM_BOT_TOKEN is not configured. Cannot start bot.")

            from utils.background_manager import BackgroundTaskManager

            self.background_tasks_manager = BackgroundTaskManager()

            admin_chat_id = SecretsManager.ADMIN_CHAT_ID
            if not admin_chat_id:
                logger.critical(
                    "CRITICAL: ADMIN_CHAT_ID is not configured. Bot interactions will be limited."
                )

            if bot_token and admin_chat_id:
                logger.info("Initializing Telegram bot handler...")
                from backtesting.trial_registry import TrialRegistry
                from modeling.artifacts import ArtifactRegistry
                from services.telegram_read_adapters import (
                    EventFeedAdapter,
                    ModelStatusAdapter,
                    OutcomeHistoryAdapter,
                    SourceHealthAdapter,
                    ValidationStatusAdapter,
                )

                self.bot_handler = TelegramBotHandler(
                    bot_token=bot_token,
                    admin_chat_id=admin_chat_id,
                    config_manager=config_manager,
                    trading_service=self.trading_service,
                    background_tasks=self.background_tasks_manager,
                    market_data_provider=getattr(
                        self.trading_service, "market_data_provider", None
                    ),
                    model_status_port=ModelStatusAdapter(ArtifactRegistry()),
                    outcome_history_port=OutcomeHistoryAdapter(self.trading_service.signal_tracker),
                    event_feed_port=EventFeedAdapter(
                        getattr(self.trading_service, "event_veto", None),
                        getattr(self.trading_service, "event_veto", None),
                    ),
                    validation_status_port=ValidationStatusAdapter(
                        TrialRegistry(
                            config_manager.get("trial_registry_path", "runs/trial_registry.db")
                        )
                    ),
                    source_health_port=SourceHealthAdapter(
                        getattr(
                            getattr(self.trading_service, "market_data_provider", None),
                            "source_health",
                            None,
                        )
                    ),
                )

                logger.info("Starting Telegram bot...")

                await self._start_telegram_with_retry()

                logger.info("Telegram bot started successfully.")

                self.trading_service.learning_alerts.attach(
                    TelegramOutcomeNotifier(
                        self.bot_handler.application.bot,
                        self.bot_handler.admin_chat_id,
                        is_muted=lambda: is_muted(
                            datetime.now(UTC),
                            config_manager.config.get("notifications_muted_until", ""),
                        ),
                    ).send
                )

                if config_manager.get("enable_scheduled_analysis", False):
                    self.background_tasks_manager.create_task(
                        self._scheduled_analysis_loop(config_manager),
                        name="ScheduledAnalysis",
                    )
                if config_manager.get("event_extraction_enabled", False) and config_manager.get(
                    "llm_enabled", False
                ):
                    self.background_tasks_manager.create_task(
                        self._event_extraction_loop(config_manager),
                        name="EventExtraction",
                    )
                if policy.enabled:
                    self.background_tasks_manager.create_task(
                        self._outcome_watch_loop(policy, config_manager),
                        name="OutcomeWatch",
                    )
                if getattr(self.trading_service, "exchange_service", None) is not None:
                    from trading.exchanges.gate_inputs import load_exchange_settings

                    self.exchange_settings = load_exchange_settings(config_manager)
                    try:
                        await self.trading_service.exchange_service.reconcile()
                    except Exception as exc:
                        logger.opt(exception=True).error(
                            f"Startup exchange reconciliation failed: {exc}"
                        )
                    self.background_tasks_manager.create_task(
                        self._exchange_reconcile_loop(),
                        name="ExchangeReconcile",
                    )
                paper_default = ConfigManager.DEFAULT_CONFIG["paper_execution_enabled"]
                if config_manager.get("paper_execution_enabled", paper_default):
                    self.background_tasks_manager.create_task(
                        self._paper_resolution_loop(config_manager),
                        name="PaperResolution",
                    )
                if bool(config_manager.get("orderbook_recorder_enabled", False)):
                    self.background_tasks_manager.create_task(
                        self._orderbook_recorder_loop(config_manager),
                        name="OrderbookRecorder",
                    )
            else:
                logger.warning("Telegram bot not started due to missing token or admin chat ID.")
                raise SystemExit(2)

            await self.shutdown_event.wait()

        except TimeoutError as e:
            logger.opt(exception=True).error(f"A component timed out during initialization: {e}")
        except RuntimeError as e:
            logger.error(f"Error during application run: {e}")
        except Exception as e:
            logger.opt(exception=True).error(f"Error during application run: {e}")
        finally:
            logger.info("Shutdown event set. Cleaning up resources...")

            if (
                self.bot_handler
                and self.bot_handler.application
                and hasattr(self.bot_handler.application, "updater")
                and self.bot_handler.application.updater.running
            ):
                try:
                    await self.bot_handler.application.updater.stop()
                    await self.bot_handler.application.stop()
                    await self.bot_handler.application.shutdown()
                except Exception as e:
                    logger.error(f"Error stopping bot: {e}")

            if self.background_tasks_manager:
                await self.background_tasks_manager.cancel_all()
            if self.scheduler_store:
                await self.scheduler_store.close()

            if self.trading_service:
                try:
                    await self.trading_service.cleanup()
                except Exception as e:
                    logger.error(f"Error cleaning up trading service: {e}")

            if getattr(self, "market_data_provider", None):
                try:
                    await self.market_data_provider.close()
                except Exception as e:
                    logger.error(f"Error closing market data provider: {e}")

            if self.resource_manager:
                try:
                    await self.resource_manager.cleanup()
                except Exception as e:
                    logger.error(f"Error cleaning up resource manager: {e}")

            logger.info("Application has been shut down gracefully.")
            self._release_instance_lock()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    app = MainApp()
    try:
        asyncio.run(app.run())
    except KeyboardInterrupt:
        logger.info("Application interrupted by user. Shutting down.")
