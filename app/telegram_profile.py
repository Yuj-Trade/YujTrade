import json
import re
import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TimedOut

from app.profile_i18n import choice_label, entry_help, entry_label, profile_language, t
from app.profile_service import APPLIED_NOTE, RESTART_NOTE, ProfileService, is_runtime_key
from config.logger import logger
from config.profile_keys import ProfileKeyStore, ProfileKeyStoreError, get_store
from config.profile_presets import detect_preset
from config.profile_schema import (
    ALL_ENTRIES,
    DIGEST_HOUR_CHOICES,
    KIND_BOOL,
    KIND_CHOICE,
    KIND_FLOAT,
    KIND_INT,
    KIND_LIST,
    KIND_MAP,
    PENDING_INPUT_SECONDS,
    PROVIDER_KEY_NAMES,
    SECTIONS,
    SECTION_ANALYSIS,
    SECTION_EXCHANGE_KEYS,
    SECTION_NOTIFICATIONS,
    SECTION_RISK,
    SECTION_SERVICE_KEYS,
    SECTION_STOP_TARGET,
    TIME_FRAMES,
    effective_step,
    entries_for_section,
    format_number,
    format_value,
    get_entry,
    is_operator_only,
)
from config.profile_validation import cross_field_warnings, risk_raising_keys
from trading.exchanges.registry import EXCHANGE_REGISTRY

VENUES_PER_PAGE = 8

EXCHANGE_FIELDS = ("api_key", "api_secret", "api_passphrase")

CREDENTIAL_PATTERN = re.compile(r"^[A-Za-z0-9+/=_.:-]+$")
CREDENTIAL_MIN_LENGTH = 20
CREDENTIAL_MAX_LENGTH = 256

SOURCE_STRING_KEYS = {
    "text": "source_text",
    "reset": "source_reset",
    "preset": "source_preset",
    "import": "source_import",
    "mute": "source_mute",
    "step": "source_step",
    "toggle": "source_toggle",
    "listall": "source_listall",
    "mapstep": "source_mapstep",
    "choice": "source_choice",
}

SECTION_STRING_KEYS = {
    "general": "menu_general",
    "exchange_keys": "menu_exchange_keys",
    "service_keys": "menu_service_keys",
    "risk": "menu_risk",
    "stop_target": "menu_stop_target",
    "analysis": "menu_analysis",
    "notifications": "menu_notifications",
    "paper": "menu_paper",
    "reporting": "menu_reporting",
}

ERROR_STRING_KEYS = {
    "Unknown profile setting.": "error_unknown_setting",
    "That setting is not runtime state.": "error_not_runtime",
    "Unknown preset group.": "error_unknown_group",
    "Unknown preset.": "error_unknown_preset",
    "Nothing to undo.": "error_nothing_to_undo",
    "That setting is operator-only and cannot be changed here.": "error_operator_only",
}

WARNING_STRING_KEYS = {
    "Max single position % is above max portfolio exposure %.": "warn_single_above_portfolio",
    "Signal minimum risk reward is below the minimum risk reward.": "warn_signal_rr",
    "Max daily loss % is above max weekly loss %.": "warn_daily_above_weekly",
    "Max weekly loss % is above max drawdown %.": "warn_weekly_above_drawdown",
    "Quiet hours start and end are the same.": "warn_quiet_equal",
    "Profit target % gives a risk reward below the minimum risk reward.": "warn_stop_target_rr",
}


def _escape(text: str) -> str:
    from app.telegram_bot import escape_markdown_v2

    return escape_markdown_v2(text)


def profile_button(label: str, callback: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(label, callback_data=callback)


def ready_venues() -> tuple[Any, ...]:
    from application.exchange_policy import STATUS_READY

    return tuple(spec for spec in EXCHANGE_REGISTRY if spec.status == STATUS_READY)


def environments_for(spec: Any) -> tuple[str, ...]:
    if getattr(spec, "sandbox_expected", None) is False:
        return ("live",)
    return ("sandbox", "live")


def looks_like_credential(text: str) -> bool:
    candidate = (text or "").strip()
    if not candidate or len(candidate.split()) != 1:
        return False
    if candidate.startswith("/"):
        return False
    if not CREDENTIAL_MIN_LENGTH <= len(candidate) <= CREDENTIAL_MAX_LENGTH:
        return False
    return bool(CREDENTIAL_PATTERN.match(candidate))


def venue_fields(spec: Any) -> tuple[str, ...]:
    fields = ["api_key", "api_secret"]
    if getattr(spec, "needs_passphrase", False):
        fields.append("api_passphrase")
    return tuple(fields)


class TelegramProfileMenu:
    def __init__(self, handler: Any):
        self.handler = handler
        self.store: ProfileKeyStore = get_store()
        self.service = ProfileService(
            handler.config_manager,
            trading_service=getattr(handler, "trading_service", None),
            market_data_provider=getattr(handler, "market_data_provider", None),
        )

    def set_store(self, store: ProfileKeyStore) -> None:
        self.store = store

    def _lang(self) -> str:
        return profile_language(self.handler.config_manager)

    def _t(self, key: str, **kwargs: Any) -> str:
        return t(self._lang(), key, **kwargs)

    def _label(self, entry: Any) -> str:
        if entry is None:
            return ""
        return entry_label(entry.key, entry, self._lang())

    def _choice(self, value: Any) -> str:
        return choice_label(value, self._lang())

    def _section_label(self, section_id: str) -> str:
        key = SECTION_STRING_KEYS.get(section_id)
        if key is not None:
            return self._t(key)
        for identifier, label, _callback in SECTIONS:
            if identifier == section_id:
                return label
        return section_id

    def _preset_label(self, name: str) -> str:
        if self._lang() == "en":
            return name.title()
        key = f"preset_{name}"
        text = self._t(key)
        return text if text != key else name.title()

    def _preset_value(self, name: str) -> str:
        if self._lang() == "en":
            return name
        key = f"preset_{name}"
        text = self._t(key)
        return text if text != key else name

    def _crumb(self, *parts: str) -> str:
        path = " › ".join(part for part in parts if part)
        if not path:
            return self._t("profile_root")
        return self._t("breadcrumb", path=path)

    def _screen(self, body: str, *parts: str) -> str:
        return f"{self._crumb(*parts)}\n{body}"

    def _nav(self, parent_callback: str) -> list[InlineKeyboardButton]:
        return [
            profile_button(self._t("button_back"), parent_callback),
            profile_button(self._t("button_home"), "pf:menu"),
        ]

    def _note(self, note: str) -> str:
        if note == APPLIED_NOTE:
            return self._t("note_applied")
        if note == RESTART_NOTE:
            return self._t("note_restart")
        return note

    def _error(self, error: str) -> str:
        key = ERROR_STRING_KEYS.get(error)
        return self._t(key) if key is not None else error

    def _error_for_key(self, error: str, key: str) -> str:
        if error in ERROR_STRING_KEYS:
            return self._error(error)
        entry = get_entry(key)
        if entry is None:
            return self._error(error)
        return self._validation_error(entry, error)

    def _validation_error(self, entry: Any, message: str) -> str:
        if self._lang() == "en":
            return message
        if message == "Time zone: unknown name":
            return self._t("error_timezone_unknown")
        prefix = f"{entry.label}: "
        if not message.startswith(prefix):
            return message
        detail = message[len(prefix) :]
        label = self._label(entry)
        if detail == "expected a boolean value":
            return self._t("error_expected_bool", label=label)
        if detail == "expected a number":
            return self._t("error_expected_number", label=label)
        if detail == "expected a whole number":
            return self._t("error_expected_whole_number", label=label)
        if detail == "expected text":
            return self._t("error_expected_text", label=label)
        if detail == "use a positive number or */N":
            return self._t("error_schedule_hour", label=label)
        if detail.startswith("choose one of "):
            allowed = ", ".join(self._choice(choice) for choice in entry.choices)
            return self._t("error_choose_one", label=label, allowed=allowed)
        if detail.startswith("choose from "):
            allowed = ", ".join(self._choice(choice) for choice in entry.choices)
            return self._t("error_choose_from", label=label, allowed=allowed)
        if detail.startswith("send {timeframe: number}"):
            allowed = ", ".join(str(choice) for choice in entry.choices)
            return self._t("error_map_value", label=label, allowed=allowed)
        if detail.startswith("expected ") or detail.startswith("at most "):
            if entry.minimum is not None and entry.maximum is not None:
                span = (
                    f"بین {format_number(entry.minimum)} تا "
                    f"{format_number(entry.maximum)}"
                )
            elif entry.minimum is not None:
                span = f"حداقل {format_number(entry.minimum)}"
            elif entry.maximum is not None:
                span = f"حداکثر {format_number(entry.maximum)}"
            else:
                return message
            return self._t("error_expected_range", label=label, range=span)
        return message

    def _history_source(self, source: Any) -> str:
        key = SOURCE_STRING_KEYS.get(str(source))
        return self._t(key) if key is not None else str(source)

    def _menu_status(self, section_id: str) -> str:
        if section_id == "general":
            language = self._choice(self.service.current("ui_language"))
            return self._t("status_language", value=language)
        if section_id == SECTION_EXCHANGE_KEYS:
            venues = self.visible_venues()
            complete = sum(
                1 for spec in venues if self._venue_complete(spec, "live")
            )
            return self._t(
                "status_set", set=complete, total=len(venues)
            )
        if section_id == SECTION_SERVICE_KEYS:
            count = sum(
                1 for name in PROVIDER_KEY_NAMES if self.store.has_provider_value(name)
            )
            return self._t(
                "status_set", set=count, total=len(PROVIDER_KEY_NAMES)
            )
        if section_id == SECTION_NOTIFICATIONS:
            enabled = bool(self.service.current("quiet_hours_enabled"))
            return self._t("state_on" if enabled else "state_off")
        if section_id == "history":
            return self._t("status_changes", count=len(self.service.history(50)))
        return self._t("status_ready")

    def _menu_item(self, label_key: str, status_id: str = "") -> str:
        label = self._t(label_key)
        status = self._menu_status(status_id)
        return f"{label} ✅ {status}"

    def _status(self, stored: bool) -> str:
        return self._t("state_set" if stored else "state_missing")

    def _environment_label(self, environment: str) -> str:
        return self._t("env_live" if environment == "live" else "env_sandbox")

    def _venue_badge(self, spec: Any) -> str:
        statuses = [
            self.store.has_exchange_value(spec.exchange_id, "live", field)
            for field in venue_fields(spec)
        ]
        if statuses and all(statuses):
            badge = "✅"
        elif any(statuses):
            badge = "⚠️"
        else:
            badge = "⬜"
        if self._attested(spec.exchange_id):
            badge = f"{badge} 🔐"
        return badge

    async def route(self, data: str, update: Any, context: Any) -> None:
        if not await self.handler._is_admin(update, context):
            return
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else "menu"
        if action == "menu":
            await self.menu(update, context)
        elif action == "section":
            await self.section(update, context, parts[2])
        elif action == "value":
            await self.value(update, context, parts[2])
        elif action == "set":
            await self.ask(update, context, parts[2])
        elif action == "choice":
            await self.save_choice(update, context, parts[2], parts[3])
        elif action == "reset":
            await self.reset(update, context, parts[2])
        elif action == "resetall":
            await self.reset_all(update, context, len(parts) > 2)
        elif action == "venue":
            await self.venue(update, context, parts[2], parts[3])
        elif action == "env":
            await self.environment(update, context, parts[2], parts[3])
        elif action == "field":
            await self.field(update, context, parts[2], parts[3], parts[4])
        elif action == "verify":
            await self.verify(update, context, parts[2], parts[3])
        elif action == "setkey":
            await self.ask_secret(update, context, "exchange", parts[2], parts[3], parts[4])
        elif action == "provider":
            await self.provider(update, context, parts[2])
        elif action == "setprovider":
            await self.ask_secret(update, context, "provider", parts[2], "", parts[2])
        elif action == "delprovider":
            await self.delete_provider(update, context, parts[2], len(parts) > 3)
        elif action == "delkey":
            await self.delete_key(update, context, parts[2], parts[3], parts[4], len(parts) > 5)
        elif action == "cancel":
            await self.cancel(update, context)
        elif action == "sectionreset":
            await self.section_reset(update, context, parts[2], len(parts) > 3)
        elif action == "step":
            await self.step_value(update, context, parts[2], parts[3])
        elif action == "toggle":
            await self.toggle_value(update, context, parts[2], parts[3])
        elif action == "listall":
            await self.list_all(update, context, parts[2])
        elif action == "mapstep":
            await self.map_step(update, context, parts[2], parts[3], parts[4])
        elif action == "preset":
            await self.preset(update, context, parts[2], parts[3])
        elif action == "mute":
            await self.mute(update, context, parts[2])
        elif action == "dashboard":
            await self.dashboard(update, context)
        elif action == "history":
            await self.history_screen(update, context)
        elif action == "undo":
            await self.undo(update, context, len(parts) > 2)
        elif action == "export":
            await self.export_values(update, context)
        elif action == "import":
            await self.ask_import(update, context)
        elif action == "help":
            await self.help_screen(update, context, parts[2])
        elif action == "confirm":
            await self.confirm_changes(update, context, parts[2])
        elif action == "wizard":
            await self.wizard(update, context, parts[2] if len(parts) > 2 else "start")

    async def _answer(self, update: Any, text: str) -> None:
        query = getattr(update, "callback_query", None)
        if query is None:
            return
        try:
            await query.answer(text)
        except (TimedOut, RetryAfter, Forbidden, BadRequest):
            logger.debug("Profile callback answer skipped.")

    async def _edit(self, update: Any, text: str, keyboard: InlineKeyboardMarkup) -> None:
        query = getattr(update, "callback_query", None)
        payload = _escape(text)
        if query is not None:
            try:
                await query.edit_message_text(
                    payload, reply_markup=keyboard, parse_mode=ParseMode.MARKDOWN_V2
                )
                return
            except BadRequest:
                message = getattr(query, "message", None)
                if message is not None:
                    await self._send_to(message, text, keyboard)
                    return
            except (TimedOut, RetryAfter, Forbidden):
                logger.warning("Profile menu reply skipped, transport unavailable.")
                return
        await self._send_to(None, text, keyboard, update=update)

    async def _send_formatted(self, update: Any, text: str) -> None:
        query = getattr(update, "callback_query", None)
        message = getattr(query, "message", None) if query is not None else None
        chat_id = getattr(message, "chat_id", None) or self.handler.admin_chat_id
        if not chat_id:
            logger.warning("Profile menu has no chat to reply to.")
            return
        try:
            await self.handler.application.bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        except (TimedOut, RetryAfter, Forbidden):
            logger.warning("Profile reply skipped, transport unavailable.")

    async def _send_to(
        self,
        message: Any,
        text: str,
        keyboard: InlineKeyboardMarkup,
        update: Any = None,
    ) -> None:
        payload = _escape(text)
        chat_id = self.handler.admin_chat_id
        if message is not None:
            chat_id = getattr(message, "chat_id", None) or chat_id
        if not chat_id:
            logger.warning("Profile menu has no chat to reply to.")
            return
        try:
            await self.handler.application.bot.send_message(
                chat_id=chat_id,
                text=payload,
                reply_markup=keyboard,
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        except (TimedOut, RetryAfter, Forbidden):
            logger.warning("Profile reply skipped, transport unavailable.")

    async def menu(self, update: Any, context: Any) -> None:
        await self._answer(update, "")
        rows: list[list[InlineKeyboardButton]] = []
        pairs = [
            (self._menu_item("menu_general", "general"), "pf:section:general"),
            (self._menu_item("menu_risk", "risk"), "pf:section:risk"),
            (
                self._menu_item("menu_stop_target", "stop_target"),
                "pf:section:stop_target",
            ),
            (self._menu_item("menu_analysis", "analysis"), "pf:section:analysis"),
            (
                self._menu_item("menu_notifications", "notifications"),
                "pf:section:notifications",
            ),
            (self._menu_item("menu_paper", "paper"), "pf:section:paper"),
            (
                self._menu_item("menu_reporting", "reporting"),
                "pf:section:reporting",
            ),
            (
                self._menu_item("menu_exchange_keys", SECTION_EXCHANGE_KEYS),
                "pf:section:exchange_keys",
            ),
            (
                self._menu_item("menu_service_keys", SECTION_SERVICE_KEYS),
                "pf:section:service_keys",
            ),
            (self._menu_item("menu_dashboard"), "pf:dashboard"),
            (self._menu_item("menu_wizard"), "pf:wizard:start"),
            (self._menu_item("menu_history", "history"), "pf:history"),
            (self._menu_item("menu_backup"), "pf:export"),
            (self._menu_item("menu_reset_all"), "pf:resetall"),
        ]
        for index in range(0, len(pairs), 2):
            chunk = pairs[index : index + 2]
            rows.append(
                [profile_button(label, callback) for label, callback in chunk]
            )
        text = f"{self._crumb()}\n{self._t('menu_title')}"
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def section(self, update: Any, context: Any, section_id: str) -> None:
        await self._answer(update, "")
        if section_id in (SECTION_EXCHANGE_KEYS, SECTION_SERVICE_KEYS):
            if section_id == SECTION_EXCHANGE_KEYS:
                await self.venues(update, context, 1)
            else:
                await self.service_keys(update, context)
            return
        rows: list[list[InlineKeyboardButton]] = []
        for entry in entries_for_section(section_id):
            if is_runtime_key(entry.key):
                continue
            rows.append(
                [
                    profile_button(
                        f"{self._label(entry)}: {self._display(entry)}",
                        f"pf:value:{entry.key}",
                    )
                ]
            )
        if section_id == SECTION_RISK:
            rows.append(
                [
                    profile_button(
                        self._t(
                            "preset_line", name=self._preset_value(self._risk_preset())
                        ),
                        "pf:menu",
                    )
                ]
            )
            for name in ("conservative", "balanced", "aggressive"):
                rows.append(
                    [
                        profile_button(
                            self._preset_label(name), f"pf:preset:risk:{name}"
                        )
                    ]
                )
        if section_id == SECTION_ANALYSIS:
            rows.append(
                [
                    profile_button(
                        self._t(
                            "strictness_line",
                            name=self._preset_value(self._strictness_preset()),
                        ),
                        "pf:menu",
                    )
                ]
            )
            for name in ("relaxed", "standard", "strict"):
                rows.append(
                    [
                        profile_button(
                            self._preset_label(name), f"pf:preset:strictness:{name}"
                        )
                    ]
                )
        if section_id == SECTION_STOP_TARGET:
            rows.append([profile_button(await self._stop_preview(), "pf:menu")])
        if section_id == SECTION_NOTIFICATIONS:
            rows.append([profile_button(self._mute_state(), "pf:menu")])
            for key, code in (
                ("button_mute_1", "1"),
                ("button_mute_6", "6"),
                ("button_mute_24", "24"),
                ("button_unmute", "off"),
            ):
                rows.append([profile_button(self._t(key), f"pf:mute:{code}")])
        if section_id not in (SECTION_EXCHANGE_KEYS, SECTION_SERVICE_KEYS):
            rows.append(
                [
                    profile_button(
                        self._t("button_reset_section"),
                        f"pf:sectionreset:{section_id}",
                    )
                ]
            )
        rows.append(self._nav("pf:menu"))
        text = f"{self._crumb(self._section_label(section_id))}\n{self._t('choose_setting')}"
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    def _risk_preset(self) -> str:
        from config.profile_presets import RISK_PRESETS

        return detect_preset(
            {
                entry.key: self.service.current(entry.key)
                for entry in entries_for_section(SECTION_RISK)
            },
            RISK_PRESETS,
        )

    def _strictness_preset(self) -> str:
        from config.profile_presets import STRICTNESS_PRESETS

        return detect_preset(
            {
                entry.key: self.service.current(entry.key)
                for entry in entries_for_section(SECTION_ANALYSIS)
            },
            STRICTNESS_PRESETS,
        )

    async def _stop_preview(self) -> str:
        mode = str(self.service.current("stop_mode"))
        if mode == "percent":
            stop_percent = float(self.service.current("stop_percent"))
            target_percent = float(self.service.current("target_percent"))
        else:
            estimate = await self._atr_stop_percent()
            if estimate is None:
                return self._t("stop_unavailable")
            stop_percent = estimate
            target_percent = stop_percent * float(self.service.current("target_min_rr_base"))
        ratio = (
            self._t("ratio_known", ratio=f"{target_percent / stop_percent:.2f}")
            if stop_percent
            else self._t("ratio_unknown")
        )
        if mode == "percent":
            return self._t(
                "stop_percent_preview",
                stop=format_number(stop_percent),
                target=format_number(target_percent),
            ) + f"\n{ratio}"
        return self._t("stop_atr_preview", stop=f"{stop_percent:.2f}") + f"\n{ratio}"

    async def _atr_stop_percent(self) -> float | None:
        provider = getattr(self.handler, "market_data_provider", None)
        store = getattr(provider, "ohlcv_store", None)
        symbols = self.handler.config_manager.get("symbols", []) or []
        if store is None or not symbols:
            return None
        try:
            from features.indicators.volatility import ATRIndicator

            frame = await store.read(str(symbols[0]), "1d", 20)
            if frame is None or len(frame) < 15:
                return None
            atr = float(ATRIndicator(14).calculate(frame).value)
            last_close = float(frame["close"].iloc[-1])
            if last_close <= 0:
                return None
            return (
                float(self.service.current("stop_atr_multiplier_base"))
                * atr
                / last_close
                * 100
            )
        except Exception:
            return None

    def _mute_state(self) -> str:
        until = str(self.service.current("notifications_muted_until") or "")
        if not until:
            return self._t("mute_not")
        return self._t("mute_until", value=until)

    def _display(self, entry: Any) -> str:
        if entry is None:
            return ""
        value = self.service.current(entry.key)
        if entry.kind == KIND_CHOICE:
            return self._choice(value)
        if entry.kind == KIND_BOOL:
            return self._t("state_on" if value else "state_off")
        if entry.kind == KIND_LIST:
            items = [self._choice(item) for item in value] if value else []
            return ", ".join(items) if items else self._t("all_values")
        if entry.kind in (KIND_FLOAT, KIND_INT):
            return format_number(value)
        return format_value(entry, value)

    def _is_default(self, entry: Any) -> bool:
        return self.service.is_default(entry.key)

    async def value(self, update: Any, context: Any, key: str) -> None:
        await self._answer(update, "")
        entry = get_entry(key)
        if entry is None or is_operator_only(key):
            await self._edit(
                update,
                self._screen(self._t("not_personalizable")),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        rows: list[list[InlineKeyboardButton]] = []
        if key == "schedule_hour":
            for choice in ("*/1", "*/2", "*/4", "*/6", "*/12", "*/24"):
                rows.append(
                    [profile_button(choice, f"pf:choice:schedule_hour:{choice}")]
                )
            rows.append(
                [profile_button(self._t("button_send_custom"), "pf:set:schedule_hour")]
            )
        elif entry.kind == KIND_CHOICE:
            current = self.service.current(key)
            for choice in entry.choices:
                label = self._choice(choice)
                if str(choice) == str(current):
                    label = f"{label} ✅ {self._t('state_set')}"
                rows.append(
                    [profile_button(label, f"pf:choice:{entry.key}:{choice}")]
                )
        elif entry.kind == KIND_BOOL:
            rows.append(
                [
                    profile_button(self._t("button_on"), f"pf:choice:{entry.key}:true"),
                    profile_button(self._t("button_off"), f"pf:choice:{entry.key}:false"),
                ]
            )
        elif entry.kind == KIND_LIST:
            for choice in entry.choices:
                current = [str(item) for item in (self.service.current(key) or [])]
                label = self._choice(choice)
                if str(choice) in current:
                    label = f"{label} ✅ {self._t('state_set')}"
                rows.append(
                    [
                        profile_button(
                            label, f"pf:toggle:{entry.key}:{choice}"
                        )
                    ]
                )
            if key == "outcome_notification_timeframes":
                rows.append(
                    [profile_button(self._t("button_all_timeframes"), f"pf:listall:{key}")]
                )
        elif entry.kind == KIND_MAP:
            current = self.service.current(key) or {}
            for choice in entry.choices:
                value = current.get(str(choice), 0)
                rows.append(
                    [
                        profile_button(
                            f"{choice}: {format_number(value)} "
                            f"{self._t('button_minus')}",
                            f"pf:mapstep:{key}:{choice}:-",
                        ),
                        profile_button(
                            self._t("button_plus"), f"pf:mapstep:{key}:{choice}:+"
                        ),
                    ]
                )
            rows.append(
                [profile_button(self._t("button_send_all"), f"pf:set:{key}")]
            )
        elif entry.kind in (KIND_FLOAT, KIND_INT):
            rows.append(
                [
                    profile_button(self._t("button_minus"), f"pf:step:{entry.key}:-"),
                    profile_button(self._t("button_plus"), f"pf:step:{entry.key}:+"),
                ]
            )
            rows.append(
                [profile_button(self._t("button_send_exact"), f"pf:set:{key}")]
            )
        else:
            rows.append(
                [profile_button(self._t("button_send_value"), f"pf:set:{key}")]
            )
        if not is_runtime_key(key):
            rows.append(
                [profile_button(self._t("button_reset_default"), f"pf:reset:{key}")]
            )
            rows.append([profile_button(self._t("button_help"), f"pf:help:{key}")])
        rows.append(self._nav(f"pf:section:{entry.section}"))
        state = self._t("default_state" if self._is_default(entry) else "changed_state")
        prompt = (
            f"{self._crumb(self._section_label(entry.section), self._label(entry))}\n"
            f"{self._label(entry)}\n"
            f"{self._t('value_current', value=self._display(entry), state=state)}\n"
            f"{self._range_text(entry)}"
        )
        await self._edit(update, prompt, InlineKeyboardMarkup(rows))

    def _range_text(self, entry: Any) -> str:
        if entry.kind == KIND_CHOICE:
            allowed = ", ".join(self._choice(choice) for choice in entry.choices)
            return self._t("allowed", values=allowed)
        if entry.kind == KIND_BOOL:
            return self._t("allowed_bool")
        if entry.kind == KIND_LIST:
            allowed = ", ".join(self._choice(choice) for choice in entry.choices)
            return self._t("allowed_list", values=allowed)
        if entry.kind == KIND_MAP:
            allowed = ", ".join(str(choice) for choice in entry.choices)
            return self._t("allowed_map", values=allowed)
        if entry.minimum is not None and entry.maximum is not None:
            return self._t(
                "range_text",
                min=format_number(entry.minimum),
                max=format_number(entry.maximum),
            )
        if entry.minimum is not None:
            return self._t("minimum_text", min=format_number(entry.minimum))
        if entry.maximum is not None:
            return self._t("maximum_text", max=format_number(entry.maximum))
        return self._t("send_new_value")

    def _current_values(self) -> dict[str, Any]:
        return {
            entry.key: self.service.current(entry.key)
            for entry in ALL_ENTRIES
            if not is_runtime_key(entry.key)
        }

    def _warning(self, message: str) -> str:
        key = WARNING_STRING_KEYS.get(message)
        return self._t(key) if key is not None else message

    async def propose(
        self,
        update: Any,
        context: Any,
        changes: dict[str, Any],
        source: str,
        back_callback: str,
    ) -> None:
        current = self._current_values()
        current.update(changes)
        risky = risk_raising_keys(changes)
        warnings = cross_field_warnings(current)
        if not risky and not warnings:
            await self._apply_changes(update, context, changes, source, back_callback)
            return
        reasons: list[str] = []
        for key in risky:
            reasons.append(
                self._t(
                    "above_safe_limit",
                    label=self._label(get_entry(key)) or key,
                )
            )
        reasons.extend(self._warning(warning) for warning in warnings)
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data["profile_confirm"] = {
            "changes": changes,
            "source": source,
            "back": back_callback,
            "expires_at": time.monotonic() + PENDING_INPUT_SECONDS,
        }
        rows = [
            [profile_button(self._t("button_save_anyway"), "pf:confirm:yes")],
            [profile_button(self._t("button_cancel"), "pf:confirm:no")],
            self._nav(back_callback),
        ]
        text = (
            f"{self._crumb()}\n{self._t('check_before_saving')}\n"
            + "\n".join(self._t("reason_bullet", reason=reason) for reason in reasons)
        )
        await self._edit(
            update,
            text,
            InlineKeyboardMarkup(rows),
        )

    async def _apply_changes(
        self,
        update: Any,
        context: Any,
        changes: dict[str, Any],
        source: str,
        back_callback: str,
    ) -> None:
        notes: list[str] = []
        applied: list[tuple[str, str]] = []
        errors: list[str] = []
        for key, value in changes.items():
            ok, error, note = self.service.save(key, value, source=source)
            if not ok:
                label = self._label(get_entry(key)) or key
                errors.append(f"{label}: {self._error_for_key(error, key)}")
                continue
            logger.info(f"Profile setting {key} updated ({note}).")
            notes.append(note)
            applied.append((key, note))
        text = self._t("saved")
        if source == "text" and len(applied) == 1 and not errors:
            key, note = applied[0]
            entry = get_entry(key)
            text = self._t(
                "saved_value",
                label=self._label(entry),
                display=self._display(entry),
                note=self._note(note),
            )
        elif notes and all(note == RESTART_NOTE for note in notes):
            text = self._t("saved_restart")
        elif notes:
            text = self._t("saved_applied")
        if errors:
            text = f"{text}\n" + "\n".join(errors)
        rows = [self._nav(back_callback)]
        await self._edit(update, self._screen(text), InlineKeyboardMarkup(rows))

    async def confirm_changes(self, update: Any, context: Any, answer: str) -> None:
        chat_data = getattr(context, "chat_data", None) or {}
        pending = chat_data.get("profile_confirm")
        if answer != "yes" or not isinstance(pending, dict):
            chat_data.pop("profile_confirm", None)
            back = pending.get("back", "pf:menu") if isinstance(pending, dict) else "pf:menu"
            await self._answer(update, self._t("cancelled"))
            await self._edit(
                update,
                self._screen(self._t("cancelled")),
                InlineKeyboardMarkup([self._nav(back)]),
            )
            return
        if time.monotonic() > float(pending.get("expires_at", 0)):
            chat_data.pop("profile_confirm", None)
            await self._answer(update, self._t("expired"))
            await self._edit(
                update,
                self._screen(self._t("input_expired")),
                InlineKeyboardMarkup([self._nav(pending.get("back", "pf:menu"))]),
            )
            return
        chat_data.pop("profile_confirm", None)
        changes = pending.get("changes") or {}
        back = str(pending.get("back", "pf:menu"))
        await self._apply_changes(
            update, context, changes, str(pending.get("source", "text")), back
        )

    async def save_choice(self, update: Any, context: Any, key: str, choice: str) -> None:
        entry = get_entry(key)
        if entry is None or is_operator_only(key):
            await self._answer(update, self._t("not_personalizable"))
            return
        await self.propose(update, context, {key: choice}, "choice", f"pf:value:{key}")

    async def ask(self, update: Any, context: Any, key: str) -> None:
        entry = get_entry(key)
        if entry is None or is_operator_only(key):
            await self._answer(update, self._t("not_personalizable"))
            return
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data["profile_pending"] = {
            "mode": "setting",
            "key": key,
            "expires_at": time.monotonic() + PENDING_INPUT_SECONDS,
        }
        await self._answer(update, self._t("ask_value"))
        rows = [[profile_button(self._t("button_cancel"), "pf:cancel")]]
        text = self._screen(
            f"{self._t('ask_value_for', label=self._label(entry), seconds=PENDING_INPUT_SECONDS)}"
            f"\n{self._t('expires_in', seconds=PENDING_INPUT_SECONDS)}"
            f"\n{self._range_text(entry)}",
            self._section_label(entry.section),
            self._label(entry),
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def cancel(self, update: Any, context: Any) -> None:
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data.pop("profile_pending", None)
        chat_data.pop("profile_confirm", None)
        chat_data.pop("profile_wizard", None)
        await self._answer(update, self._t("cancelled"))
        await self.menu(update, context)

    async def reset(self, update: Any, context: Any, key: str) -> None:
        entry = get_entry(key)
        if entry is None or is_runtime_key(key):
            await self._answer(update, self._t("not_personalizable"))
            return
        ok, error, note = self.service.reset(key)
        await self._answer(update, self._error(error) or self._note(note))
        if ok:
            logger.info(f"Profile setting {key} reset ({note}).")
            await self.value(update, context, key)
            return
        await self._edit(
            update,
            self._screen(self._error_for_key(error, key)),
            InlineKeyboardMarkup([self._nav("pf:menu")]),
        )

    async def reset_all(self, update: Any, context: Any, confirmed: bool) -> None:
        await self._answer(update, "")
        if not confirmed:
            rows = [
                [
                    profile_button(
                        self._t("reset_all_confirm"), "pf:resetall:confirm"
                    )
                ],
                [profile_button(self._t("button_cancel"), "pf:menu")],
            ]
            await self._edit(
                update,
                f"{self._crumb()}\n{self._t('reset_all_question')}",
                InlineKeyboardMarkup(rows),
            )
            return
        restart_needed = False
        for entry in ALL_ENTRIES:
            if is_runtime_key(entry.key):
                continue
            _, _, note = self.service.reset(entry.key)
            if note == RESTART_NOTE:
                restart_needed = True
        logger.info("Profile reset to defaults.")
        text = self._t(
            "defaults_restored_restart" if restart_needed else "defaults_restored"
        )
        await self._edit(
            update, self._screen(text), InlineKeyboardMarkup([self._nav("pf:menu")])
        )

    async def section_reset(
        self, update: Any, context: Any, section_id: str, confirmed: bool
    ) -> None:
        if section_id in (SECTION_EXCHANGE_KEYS, SECTION_SERVICE_KEYS):
            await self._answer(update, self._t("keys_managed"))
            return
        if not confirmed:
            rows = [
                [
                    profile_button(
                        self._t("button_reset_section"),
                        f"pf:sectionreset:{section_id}:confirm",
                    )
                ],
                [
                    profile_button(
                        self._t("button_cancel"), f"pf:section:{section_id}"
                    )
                ],
            ]
            await self._edit(
                update,
                f"{self._crumb(self._section_label(section_id))}\n"
                f"{self._t('reset_section_question')}",
                InlineKeyboardMarkup(rows),
            )
            return
        restart_needed = False
        for entry in entries_for_section(section_id):
            if is_runtime_key(entry.key):
                continue
            _, _, note = self.service.reset(entry.key)
            if note == RESTART_NOTE:
                restart_needed = True
        text = self._t(
            "section_restored_restart" if restart_needed else "section_restored"
        )
        await self._edit(
            update,
            text,
            InlineKeyboardMarkup([self._nav(f"pf:section:{section_id}")]),
        )

    async def step_value(self, update: Any, context: Any, key: str, direction: str) -> None:
        entry = get_entry(key)
        if entry is None or entry.kind not in (KIND_FLOAT, KIND_INT):
            await self._answer(update, self._t("not_steppable"))
            return
        step = effective_step(entry)
        current = float(self.service.current(key))
        target = current + step if direction == "+" else current - step
        decimals = len(f"{step:g}".split(".")[1]) if "." in f"{step:g}" else 0
        target = round(target / step) * step
        target = round(target, decimals)
        if entry.minimum is not None:
            target = max(float(entry.minimum), target)
        if entry.maximum is not None:
            target = min(float(entry.maximum), target)
        if target == current:
            await self._answer(update, self._t("already_at_limit"))
            return
        value: Any = int(target) if entry.kind == KIND_INT else float(target)
        await self.propose(update, context, {key: value}, "step", f"pf:value:{key}")

    async def toggle_value(self, update: Any, context: Any, key: str, choice: str) -> None:
        entry = get_entry(key)
        if entry is None or entry.kind != KIND_LIST:
            await self._answer(update, self._t("not_list"))
            return
        current = [str(item) for item in (self.service.current(key) or [])]
        if str(choice) in current:
            current = [item for item in current if item != str(choice)]
        else:
            current.append(str(choice))
        ordered = [str(item) for item in entry.choices if str(item) in current]
        if not ordered and key in ("full_analyze_timeframes", "outcome_notification_kinds"):
            await self._answer(update, self._t("keep_one"))
            return
        await self.propose(update, context, {key: ordered}, "toggle", f"pf:value:{key}")

    async def list_all(self, update: Any, context: Any, key: str) -> None:
        entry = get_entry(key)
        if entry is None or entry.kind != KIND_LIST:
            await self._answer(update, self._t("not_list"))
            return
        await self.propose(update, context, {key: []}, "listall", f"pf:value:{key}")

    async def map_step(
        self, update: Any, context: Any, key: str, timeframe: str, direction: str
    ) -> None:
        entry = get_entry(key)
        if entry is None or entry.kind != KIND_MAP:
            await self._answer(update, self._t("not_map"))
            return
        current = dict(self.service.current(key) or {})
        value = float(current.get(str(timeframe), 0.0))
        value = value + 1.0 if direction == "+" else value - 1.0
        value = max(0.0, min(100.0, value))
        current[str(timeframe)] = value
        await self.propose(update, context, {key: current}, "mapstep", f"pf:value:{key}")

    async def preset(self, update: Any, context: Any, group: str, name: str) -> None:
        ok, error, note = self.service.apply_preset(group, name)
        await self._answer(update, self._error(error) or self._note(note))
        section = SECTION_RISK if group == "risk" else SECTION_ANALYSIS
        await self.section(update, context, section)

    async def mute(self, update: Any, context: Any, code: str) -> None:
        from datetime import UTC, datetime, timedelta

        if code == "off":
            ok, error, note = self.service.reset("notifications_muted_until")
            await self._answer(update, self._error(error) or self._note(note))
        else:
            hours = int(code)
            until = datetime.now(UTC) + timedelta(hours=hours)
            ok, error, note = self.service.save(
                "notifications_muted_until", until.isoformat(), source="mute"
            )
            await self._answer(update, self._error(error) or self._note(note))
        await self.section(update, context, SECTION_NOTIFICATIONS)

    def _history_value(self, entry: Any, value: Any) -> str:
        if value is None:
            return "-"
        if entry is None:
            return str(value)
        if entry.kind == KIND_CHOICE:
            return self._choice(value)
        if entry.kind == KIND_BOOL:
            return self._t("state_on" if value else "state_off")
        if entry.kind == KIND_LIST:
            items = [self._choice(item) for item in value] if value else []
            return ", ".join(items) if items else self._t("all_values")
        if entry.kind in (KIND_FLOAT, KIND_INT):
            return format_number(value)
        if entry.kind == KIND_MAP:
            return format_value(entry, value)
        return str(value)

    def _dashboard_lines(self) -> list[str]:
        lines = [
            self._t("dash_risk_preset", value=self._preset_label(self._risk_preset())),
            self._t(
                "dash_strictness",
                value=self._preset_label(self._strictness_preset()),
            ),
        ]
        enabled = bool(self.service.current("quiet_hours_enabled"))
        if enabled:
            start = int(self.service.current("quiet_hours_start"))
            end = int(self.service.current("quiet_hours_end"))
            zone = str(self.service.current("quiet_hours_timezone"))
            lines.append(self._t("dash_quiet_on", start=start, end=end, zone=zone))
        else:
            lines.append(self._t("dash_quiet_off"))
        lines.append(self._mute_state())
        digest = int(self.service.current("daily_digest_hour"))
        if digest >= 0:
            lines.append(self._t("dash_digest", value=digest))
        else:
            lines.append(self._t("dash_digest_off"))
        scheduled = bool(self.service.current("enable_scheduled_analysis"))
        lines.append(
            self._t(
                "dash_scheduled",
                state=self._t("state_on" if scheduled else "state_off"),
            )
        )
        if digest >= 0 and not scheduled:
            lines.append(self._t("dash_warning"))
        venues = self.visible_venues()
        complete = sum(1 for spec in venues if self._venue_complete(spec, "live"))
        lines.append(self._t("dash_venues", complete=complete, total=len(venues)))
        attested = [
            str(item)
            for item in (self.handler.config_manager.get("exchange_attested_keys", []) or [])
        ]
        if attested:
            lines.append(self._t("dash_attested", names=", ".join(attested)))
        else:
            lines.append(self._t("dash_attested_none"))
        set_keys = sum(
            1 for name in PROVIDER_KEY_NAMES if self.store.has_provider_value(name)
        )
        lines.append(
            self._t(
                "dash_service_keys", set=set_keys, total=len(PROVIDER_KEY_NAMES)
            )
        )
        pending = self.service.pending_restart()
        if pending:
            labels = ", ".join(self._label(entry) for entry in pending)
            lines.append(self._t("dash_pending_restart", labels=labels))
        history = self.service.history(1)
        if history:
            item = history[0]
            entry = get_entry(str(item.get("key", "")))
            label = self._label(entry) if entry is not None else str(item.get("key", ""))
            old = self._history_value(entry, item.get("old"))
            new = self._history_value(entry, item.get("new"))
            lines.append(
                self._t(
                    "dash_last_change",
                    value=(
                        f"{label}: {old} → {new} "
                        f"({self._history_source(item.get('source', ''))})"
                    ),
                )
            )
        return lines

    async def dashboard(self, update: Any, context: Any) -> None:
        await self._answer(update, "")
        lines = [self._crumb(self._t("menu_dashboard"))]
        lines.extend(self._dashboard_lines())
        rows = [
            [profile_button(self._t("menu_history"), "pf:history")],
            [profile_button(self._t("menu_exchange_keys"), "pf:section:exchange_keys")],
            self._nav("pf:menu"),
        ]
        await self._edit(update, "\n".join(lines), InlineKeyboardMarkup(rows))

    def _venue_complete(self, spec: Any, environment: str) -> bool:
        return all(
            self.store.has_exchange_value(spec.exchange_id, environment, field)
            for field in venue_fields(spec)
        )

    async def history_screen(self, update: Any, context: Any) -> None:
        await self._answer(update, "")
        lines = [self._crumb(self._t("menu_history"))]
        for item in self.service.history(10):
            entry = get_entry(str(item.get("key", "")))
            label = self._label(entry) if entry is not None else str(item.get("key", ""))
            old = self._history_value(entry, item.get("old"))
            new = self._history_value(entry, item.get("new"))
            stamp = str(item.get("at", ""))[:16].replace("T", " ")
            lines.append(
                self._t(
                    "history_line",
                    time=stamp,
                    label=label,
                    old=old,
                    new=new,
                    source=self._history_source(item.get("source", "")),
                )
            )
        if len(lines) == 1:
            lines.append(self._t("no_changes"))
        rows = [
            [profile_button(self._t("button_undo_last"), "pf:undo")],
            self._nav("pf:menu"),
        ]
        await self._edit(update, "\n".join(lines), InlineKeyboardMarkup(rows))

    async def undo(self, update: Any, context: Any, confirmed: bool) -> None:
        if not confirmed:
            rows = [
                [profile_button(self._t("button_undo_last"), "pf:undo:confirm")],
                [profile_button(self._t("button_cancel"), "pf:menu")],
            ]
            await self._edit(
                update,
                f"{self._crumb(self._t('menu_history'))}\n{self._t('undo_question')}",
                InlineKeyboardMarkup(rows),
            )
            return
        ok, error, note = self.service.undo_last()
        await self._answer(update, self._error(error) or self._note(note))
        text = self._error(error) if not ok else self._t("undone", note=self._note(note))
        await self._edit(
            update, self._screen(text), InlineKeyboardMarkup([self._nav("pf:history")])
        )

    async def export_values(self, update: Any, context: Any) -> None:
        await self._answer(update, "")
        payload = {
            entry.key: self.service.current(entry.key)
            for entry in ALL_ENTRIES
            if not is_runtime_key(entry.key) and not is_operator_only(entry.key)
        }
        text = json.dumps(payload, sort_keys=True, indent=2)
        if len(text) > 3500:
            await self._edit(
                update,
                self._screen(self._t("too_long")),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        from app.telegram_bot import escape_code_span, escape_markdown_v2

        crumb = self._crumb(self._t("menu_backup"))
        intro = escape_markdown_v2(f"{crumb}\n{self._t('backup_intro')}")
        body = escape_code_span(text)
        await self._send_formatted(update, f"{intro}\n```\n{body}\n```")

    async def ask_import(self, update: Any, context: Any) -> None:
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data["profile_pending"] = {
            "mode": "import",
            "expires_at": time.monotonic() + PENDING_INPUT_SECONDS,
        }
        await self._answer(update, self._t("import_ask"))
        rows = [[profile_button(self._t("button_cancel"), "pf:cancel")]]
        text = (
            f"{self._crumb(self._t('menu_backup'))}\n"
            f"{self._t('import_ask_timed', seconds=PENDING_INPUT_SECONDS)}\n"
            f"{self._t('expires_in', seconds=PENDING_INPUT_SECONDS)}"
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def import_values(self, update: Any, context: Any, raw: str) -> None:
        message = getattr(update, "message", None)
        if len(raw) > 8000:
            await self._send_to(
                message,
                self._t("import_too_long"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            await self._send_to(
                message,
                self._t("import_bad_json"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        if not isinstance(payload, dict):
            await self._send_to(
                message,
                self._t("import_not_object"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        pairs: list[tuple[str, Any]] = []
        skipped: list[str] = []
        errors: list[str] = []
        base = self._current_values()
        for key, value in payload.items():
            name = str(key)
            if is_runtime_key(name):
                skipped.append(self._t("skip_runtime", key=name))
                continue
            entry = get_entry(name)
            if entry is None:
                skipped.append(self._t("skip_unknown", key=name))
                continue
            if is_operator_only(name):
                skipped.append(self._t("skip_operator", key=name))
                continue
            problem = self.service.validate(name, value)
            if problem:
                errors.append(f"{name}: {self._validation_error(entry, problem)}")
                continue
            merged = dict(base)
            merged[name] = value
            if risk_raising_keys({name: value}) or cross_field_warnings(merged):
                skipped.append(self._t("skip_confirm", keys=name))
                continue
            pairs.append((name, value))
        import_errors = self.service.import_values(pairs)
        for text in import_errors:
            name, _, detail = str(text).partition(":")
            entry = get_entry(name.strip())
            reason = (
                self._validation_error(entry, detail.strip())
                if entry is not None
                else detail.strip()
            )
            errors.append(f"{name.strip()}: {reason}")
        reasons = ", ".join(skipped) if skipped else self._t("import_none")
        text = self._t(
            "import_result",
            count=len(pairs) - len(import_errors),
            skipped=len(skipped),
            reasons=reasons,
        )
        if errors:
            text = f"{text}{self._t('import_errors', errors=', '.join(errors))}"
        text = f"{self._crumb(self._t('menu_backup'))}\n{text}"
        await self._send_to(
            message, text, InlineKeyboardMarkup([self._nav("pf:menu")])
        )

    async def help_screen(self, update: Any, context: Any, key: str) -> None:
        await self._answer(update, "")
        entry = get_entry(key)
        if entry is None:
            await self._edit(
                update,
                self._t("unknown_setting"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        text = entry_help(key, self._lang()) or self._t("no_help")
        crumb = self._crumb(
            self._section_label(entry.section), self._label(entry), self._t("button_help")
        )
        await self._edit(
            update,
            f"{crumb}\n{self._label(entry)}\n{text}",
            InlineKeyboardMarkup([self._nav(f"pf:value:{key}")]),
        )

    async def wizard(self, update: Any, context: Any, action: str) -> None:
        chat_data = getattr(context, "chat_data", None) or {}
        state = chat_data.get("profile_wizard") or {"step": 0}
        if action == "cancel":
            chat_data.pop("profile_wizard", None)
            await self.menu(update, context)
            return
        if action == "done":
            chat_data.pop("profile_wizard", None)
            await self._answer(update, self._t("wizard_finished"))
            await self.dashboard(update, context)
            return
        step = int(state.get("step", 0))
        if action == "next":
            step += 1
        elif action == "back":
            step = max(0, step - 1)
        elif action == "skip":
            step += 1
        elif action == "start":
            step = 0
        chat_data["profile_wizard"] = {"step": step}
        await self._wizard_step(update, context, step)

    def _wizard_nav(self) -> list[InlineKeyboardButton]:
        return [
            profile_button(self._t("button_next"), "pf:wizard:next"),
            profile_button(self._t("button_skip"), "pf:wizard:skip"),
        ]

    async def _wizard_step(self, update: Any, context: Any, step: int) -> None:
        crumb = self._crumb(self._t("menu_wizard"))
        if step == 0:
            rows = [
                [
                    profile_button(
                        self._t("button_language_en"), "pf:choice:ui_language:en"
                    ),
                    profile_button(
                        self._t("button_language_fa"), "pf:choice:ui_language:fa"
                    ),
                ],
                self._wizard_nav(),
            ]
            await self._edit(
                update,
                f"{crumb}\n{self._t('wizard_step_1')}",
                InlineKeyboardMarkup(rows),
            )
            return
        if step == 1:
            rows = [
                [
                    profile_button(
                        self._preset_label("conservative"),
                        "pf:preset:risk:conservative",
                    )
                ],
                [
                    profile_button(
                        self._preset_label("balanced"), "pf:preset:risk:balanced"
                    )
                ],
                [
                    profile_button(
                        self._preset_label("aggressive"), "pf:preset:risk:aggressive"
                    )
                ],
                self._wizard_nav(),
            ]
            await self._edit(
                update,
                f"{crumb}\n{self._t('wizard_step_2')}",
                InlineKeyboardMarkup(rows),
            )
            return
        if step == 2:
            rows = [
                [
                    profile_button(
                        self._preset_label("relaxed"),
                        "pf:preset:strictness:relaxed",
                    )
                ],
                [
                    profile_button(
                        self._preset_label("standard"),
                        "pf:preset:strictness:standard",
                    )
                ],
                [
                    profile_button(
                        self._preset_label("strict"),
                        "pf:preset:strictness:strict",
                    )
                ],
                self._wizard_nav(),
            ]
            await self._edit(
                update,
                f"{crumb}\n{self._t('wizard_step_3')}",
                InlineKeyboardMarkup(rows),
            )
            return
        if step == 3:
            rows = []
            current = [
                str(item)
                for item in (self.service.current("full_analyze_timeframes") or [])
            ]
            for choice in TIME_FRAMES:
                label = str(choice)
                if str(choice) in current:
                    label = f"{label} ✅ {self._t('state_set')}"
                rows.append(
                    [
                        profile_button(
                            label,
                            f"pf:toggle:full_analyze_timeframes:{choice}",
                        )
                    ]
                )
            rows.append(self._wizard_nav())
            await self._edit(
                update,
                f"{crumb}\n{self._t('wizard_step_4')}",
                InlineKeyboardMarkup(rows),
            )
            return
        if step == 4:
            rows = [
                [
                    profile_button(
                        self._t("button_quiet_on"),
                        "pf:choice:quiet_hours_enabled:true",
                    ),
                    profile_button(
                        self._t("button_quiet_off"),
                        "pf:choice:quiet_hours_enabled:false",
                    ),
                ],
            ]
            for hour in DIGEST_HOUR_CHOICES:
                label = (
                    self._t("button_digest_off")
                    if hour < 0
                    else self._t("button_digest_at", hour=hour)
                )
                rows.append(
                    [profile_button(label, f"pf:choice:daily_digest_hour:{hour}")]
                )
            rows.append(self._wizard_nav())
            await self._edit(
                update,
                f"{crumb}\n{self._t('wizard_step_5')}",
                InlineKeyboardMarkup(rows),
            )
            return
        if step == 5:
            rows = [
                [profile_button(self._t("menu_exchange_keys"), "pf:section:exchange_keys")],
                self._wizard_nav(),
            ]
            await self._edit(
                update,
                f"{crumb}\n{self._t('wizard_step_6')}",
                InlineKeyboardMarkup(rows),
            )
            return
        if step == 6:
            lines = [crumb, self._t("wizard_step_7")]
            lines.extend(self._dashboard_lines())
            rows = [
                [profile_button(self._t("button_done"), "pf:wizard:done")],
                [profile_button(self._t("button_back"), "pf:wizard:back")],
            ]
            await self._edit(update, "\n".join(lines), InlineKeyboardMarkup(rows))
            return
        rows = [
            [profile_button(self._t("button_done"), "pf:wizard:done")],
            self._nav("pf:menu"),
        ]
        await self._edit(
            update,
            f"{crumb}\n{self._t('wizard_complete')}",
            InlineKeyboardMarkup(rows),
        )

    def _access_profile(self) -> str:
        from application.exchange_policy import PROFILE_GENERAL

        return str(
            self.handler.config_manager.get("exchange_access_profile", PROFILE_GENERAL)
        )

    def visible_venues(self) -> tuple[Any, ...]:
        from application.exchange_policy import scope_matches_profile

        profile = self._access_profile()
        return tuple(
            spec
            for spec in ready_venues()
            if scope_matches_profile(spec.access_scope, profile)
        )

    def _attested(self, exchange_id: str) -> bool:
        attested = self.handler.config_manager.get("exchange_attested_keys", []) or []
        return exchange_id in [str(item) for item in attested]

    def _attestation_note(self, exchange_id: str) -> str:
        if not self._attested(exchange_id):
            return ""
        return self._t("attestation_note", id=exchange_id)

    async def venues(self, update: Any, context: Any, page: str) -> None:
        await self._answer(update, "")
        venues = self.visible_venues()
        hidden = len(ready_venues()) - len(venues)
        number = max(1, int(page or 1))
        start = (number - 1) * VENUES_PER_PAGE
        chunk = venues[start : start + VENUES_PER_PAGE]
        rows = []
        for spec in chunk:
            rows.append(
                [
                    profile_button(
                        f"{self._venue_badge(spec)} {spec.display_name} "
                        f"({spec.exchange_id})",
                        f"pf:venue:{spec.exchange_id}:{number}",
                    )
                ]
            )
        if start + VENUES_PER_PAGE < len(venues):
            rows.append(
                [
                    profile_button(
                        self._t("button_next_page"),
                        f"pf:venue:list:{number + 1}",
                    )
                ]
            )
        if number > 1:
            rows.append(
                [
                    profile_button(
                        self._t("button_previous_page"),
                        f"pf:venue:list:{number - 1}",
                    )
                ]
            )
        rows.append(self._nav("pf:menu"))
        text = (
            f"{self._crumb(self._t('menu_exchange_keys'))}\n"
            f"{self._t('venues_page', profile=self._access_profile(), count=hidden)}"
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def venue(self, update: Any, context: Any, exchange_id: str, page: str) -> None:
        await self._answer(update, "")
        if exchange_id == "list":
            await self.venues(update, context, page)
            return
        spec = self._spec(exchange_id)
        if spec is None:
            await self._edit(
                update,
                self._t("unknown_venue"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        rows = []
        for environment in environments_for(spec):
            rows.append(
                [
                    profile_button(
                        self._environment_label(environment),
                        f"pf:env:{spec.exchange_id}:{environment}",
                    )
                ]
            )
        rows.append(self._nav("pf:venue:list:1"))
        saved = [
            field
            for field in venue_fields(spec)
            if self.store.has_exchange_value(spec.exchange_id, "live", field)
        ]
        missing = [
            field for field in venue_fields(spec) if field not in saved
        ]
        saved_text = ", ".join(saved) if saved else self._t("keys_none")
        missing_text = ", ".join(missing) if missing else self._t("keys_none")
        text = (
            f"{self._crumb(self._t('menu_exchange_keys'), spec.display_name)}\n"
            f"{self._t('venue_page', name=spec.display_name)}\n"
            f"{self._t('keys_saved', fields=saved_text)}\n"
            f"{self._t('keys_missing', fields=missing_text)}"
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def environment(
        self, update: Any, context: Any, exchange_id: str, environment: str
    ) -> None:
        await self._answer(update, "")
        spec = self._spec(exchange_id)
        if spec is None or environment not in environments_for(spec):
            await self._edit(
                update,
                self._t("unknown_env"),
                InlineKeyboardMarkup([self._nav("pf:venue:list:1")]),
            )
            return
        rows = []
        status_lines = []
        for field in venue_fields(spec):
            stored = self.store.has_exchange_value(exchange_id, environment, field)
            status = self._status(stored)
            status_lines.append(f"{field}: {status}")
            rows.append(
                [
                    profile_button(
                        f"{field}: {status}",
                        f"pf:field:{exchange_id}:{environment}:{field}",
                    )
                ]
            )
        if getattr(spec, "permission_endpoint", None):
            rows.append(
                [
                    profile_button(
                        self._t("button_verify_keys"),
                        f"pf:verify:{spec.exchange_id}:{environment}",
                    )
                ]
            )
        rows.append(self._nav(f"pf:venue:{exchange_id}:1"))
        safety = self._t(
            "live_safety" if environment == "live" else "sandbox_safety"
        )
        text = (
            f"{self._crumb(self._t('menu_exchange_keys'), spec.display_name, self._environment_label(environment))}\n"
            f"{self._t('env_screen', name=spec.display_name, environment=self._environment_label(environment))}\n"
            + "\n".join(status_lines)
            + f"\n{safety}"
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def verify(self, update: Any, context: Any, exchange_id: str, environment: str) -> None:
        import asyncio

        await self._answer(update, "")
        spec = self._spec(exchange_id)
        crumb = self._crumb(
            self._t("menu_exchange_keys"),
            spec.display_name if spec is not None else exchange_id,
            self._environment_label(environment),
        )
        if spec is None or environment not in environments_for(spec):
            await self._edit(
                update,
                f"{crumb}\n{self._t('unknown_env')}",
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        if not getattr(spec, "permission_endpoint", None):
            await self._edit(
                update,
                f"{crumb}\n{self._t('verify_no_endpoint')}",
                InlineKeyboardMarkup([self._nav(f"pf:env:{exchange_id}:{environment}")]),
            )
            return
        service = getattr(self.handler.trading_service, "exchange_service", None)
        check = getattr(service, "permission_check", None)
        if check is None:
            await self._edit(
                update,
                f"{crumb}\n{self._t('verify_unavailable')}",
                InlineKeyboardMarkup([self._nav(f"pf:env:{exchange_id}:{environment}")]),
            )
            return
        try:
            ok = await asyncio.wait_for(check(spec), timeout=20.0)
        except TimeoutError:
            await self._edit(
                update,
                f"{crumb}\n{self._t('verify_timeout')}",
                InlineKeyboardMarkup([self._nav(f"pf:env:{exchange_id}:{environment}")]),
            )
            return
        except Exception as exc:
            logger.warning(f"Key verification failed for {exchange_id}: {exc}")
            await self._edit(
                update,
                f"{crumb}\n{self._t('verify_unavailable')}",
                InlineKeyboardMarkup([self._nav(f"pf:env:{exchange_id}:{environment}")]),
            )
            return
        text = self._t("verify_ok" if ok else "verify_failed")
        await self._edit(
            update,
            f"{crumb}\n{text}",
            InlineKeyboardMarkup([self._nav(f"pf:env:{exchange_id}:{environment}")]),
        )

    async def field(
        self, update: Any, context: Any, exchange_id: str, environment: str, field: str
    ) -> None:
        await self._answer(update, "")
        spec = self._spec(exchange_id)
        if spec is None or field not in EXCHANGE_FIELDS:
            await self._edit(
                update,
                self._t("unknown_field"),
                InlineKeyboardMarkup([self._nav("pf:venue:list:1")]),
            )
            return
        if environment not in environments_for(spec):
            await self._edit(
                update,
                self._t("no_sandbox"),
                InlineKeyboardMarkup([self._nav(f"pf:venue:{exchange_id}:1")]),
            )
            return
        stored = self.store.has_exchange_value(exchange_id, environment, field)
        rows = [
            [
                profile_button(
                    self._t("button_send_key_now"),
                    f"pf:setkey:{exchange_id}:{environment}:{field}",
                )
            ],
        ]
        rows.append(self._nav(f"pf:env:{exchange_id}:{environment}"))
        status = self._status(stored)
        safety = self._t(
            "live_safety" if environment == "live" else "sandbox_safety"
        )
        text = (
            f"{self._crumb(self._t('menu_exchange_keys'), spec.display_name, self._environment_label(environment), field)}\n"
            f"{self._t('field_screen', name=spec.display_name, environment=self._environment_label(environment), field=field, status=status, safety=safety)}"
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def service_keys(self, update: Any, context: Any) -> None:
        rows = []
        for entry in entries_for_section(SECTION_SERVICE_KEYS):
            rows.append(
                [
                    profile_button(
                        f"{self._label(entry)}: {self._display(entry)}",
                        f"pf:value:{entry.key}",
                    )
                ]
            )
        for name in PROVIDER_KEY_NAMES:
            stored = self.store.has_provider_value(name)
            rows.append(
                [
                    profile_button(
                        f"{name}: {self._status(stored)}",
                        f"pf:provider:{name}",
                    )
                ]
            )
        rows.append(self._nav("pf:menu"))
        text = (
            f"{self._crumb(self._t('menu_service_keys'))}\n"
            f"{self._t('service_keys_title')}"
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def provider(self, update: Any, context: Any, name: str) -> None:
        await self._answer(update, "")
        if name not in PROVIDER_KEY_NAMES:
            await self._edit(
                update,
                self._t("unknown_service_key"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        stored = self.store.has_provider_value(name)
        rows = [
            [
                profile_button(
                    self._t("button_send_key_now"), f"pf:setprovider:{name}"
                )
            ],
            [
                profile_button(
                    self._t("button_delete_key"), f"pf:delprovider:{name}"
                )
            ],
            self._nav("pf:section:service_keys"),
        ]
        status = self._status(stored)
        text = (
            f"{self._crumb(self._t('menu_service_keys'), name)}\n"
            f"{self._t('service_status', name=name, status=status)}"
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def delete_provider(self, update: Any, context: Any, name: str, confirmed: bool) -> None:
        await self._answer(update, "")
        if not confirmed:
            rows = [
                [
                    profile_button(
                        self._t("button_delete_key"),
                        f"pf:delprovider:{name}:confirm",
                    )
                ],
                [profile_button(self._t("button_cancel"), f"pf:provider:{name}")],
            ]
            await self._edit(
                update,
                f"{self._crumb(self._t('menu_service_keys'), name)}\n"
                f"{self._t('delete_provider_question', name=name)}",
                InlineKeyboardMarkup(rows),
            )
            return
        self.store.delete_provider_value(name)
        self.service.rebuild_provider_fetchers()
        logger.info(f"Profile provider key deleted for {name}.")
        await self._edit(
            update,
            self._screen(self._t("key_deleted")),
            InlineKeyboardMarkup([self._nav("pf:section:service_keys")]),
        )

    async def ask_secret(
        self,
        update: Any,
        context: Any,
        kind: str,
        exchange_id: str,
        environment: str,
        field: str,
    ) -> None:
        if not self.store.available():
            await self._answer(update, self._t("no_encryption"))
            return
        spec = self._spec(exchange_id)
        if kind != "provider" and (
            spec is None or environment not in environments_for(spec)
        ):
            await self._answer(update, self._t("no_sandbox"))
            return
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data["profile_pending"] = {
            "mode": "secret",
            "kind": kind,
            "exchange_id": exchange_id,
            "environment": environment,
            "field": field,
            "expires_at": time.monotonic() + PENDING_INPUT_SECONDS,
        }
        await self._answer(update, self._t("ask_key"))
        rows = [[profile_button(self._t("button_cancel"), "pf:cancel")]]
        if kind == "provider":
            crumb = self._crumb(self._t("menu_service_keys"), field)
            safety = ""
        else:
            crumb = self._crumb(
                self._t("menu_exchange_keys"),
                spec.display_name,
                self._environment_label(environment),
                field,
            )
            safety = self._t(
                "live_safety" if environment == "live" else "sandbox_safety"
            )
        text = (
            f"{crumb}\n{self._t('secret_prompt', field=field)}\n"
            f"{self._t('expires_in', seconds=PENDING_INPUT_SECONDS)}"
        )
        if safety:
            text = f"{text}\n{safety}"
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def consume_text(self, update: Any, context: Any) -> bool:
        chat_data = getattr(context, "chat_data", None) or {}
        pending = chat_data.get("profile_pending")
        message = getattr(update, "message", None)
        text = getattr(message, "text", "") or ""
        if pending:
            if time.monotonic() > float(pending.get("expires_at", 0)):
                chat_data.pop("profile_pending", None)
                await self._send_to(
                    message,
                    self._t("input_expired"),
                    InlineKeyboardMarkup([self._nav("pf:menu")]),
                )
                return True
        elif looks_like_credential(text):
            await self._delete_message(update)
            await self._send_to(
                message,
                self._t("credential_warning"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return True
        else:
            return False
        mode = str(pending.get("mode", "setting"))
        if mode == "import":
            chat_data.pop("profile_pending", None)
            await self.import_values(update, context, text)
            return True
        chat_data.pop("profile_pending", None)
        if mode == "setting":
            key = str(pending.get("key"))
            entry = get_entry(key)
            message_text = self.service.validate(key, text)
            if message_text:
                await self._send_to(
                    message,
                    self._error_for_key(message_text, key),
                    InlineKeyboardMarkup([self._nav(f"pf:value:{key}")]),
                )
                return True
            from config.profile_schema import parse_value

            accepted, value, _ = parse_value(entry, text)
            if not accepted:
                await self._send_to(
                    message,
                    self._t("invalid_value"),
                    InlineKeyboardMarkup([self._nav(f"pf:value:{key}")]),
                )
                return True
            await self.propose(update, context, {key: value}, "text", f"pf:value:{key}")
            return True
        stored = await self._store_secret(pending, text)
        reason = str(stored.get("reason", ""))
        if reason:
            reply = self._t(
                "not_saved", label=stored["label"], reason=reason
            )
        else:
            note = stored.get("note", "")
            suffix = f" ({note})" if note else ""
            state = self._t("state_set" if stored["stored"] else "state_missing")
            reply = (
                self._t("secret_status", label=stored["label"], state=state)
                + suffix
            )
        await self._send_to(
            message, reply, InlineKeyboardMarkup([self._nav("pf:menu")])
        )
        await self._delete_message(update)
        return True

    async def _store_secret(self, pending: dict[str, Any], text: str) -> dict[str, Any]:
        value = text.strip()
        exchange_id = str(pending.get("exchange_id", ""))
        environment = str(pending.get("environment", ""))
        field = str(pending.get("field", ""))
        kind = str(pending.get("kind", ""))
        label = f"{exchange_id} {environment} {field}"
        if not value:
            return {"stored": False, "label": label, "reason": "", "note": ""}
        note = ""
        try:
            if kind == "provider":
                self.store.set_provider_value(field, value)
                self.service.rebuild_provider_fetchers()
            else:
                self.store.set_exchange_value(exchange_id, environment, field, value)
                note = self._attestation_note(exchange_id)
                self.service.drop_venue_state(exchange_id)
        except OSError:
            logger.error(f"Profile key save failed ({field}): filesystem error.")
            return {
                "stored": False,
                "label": label,
                "reason": self._t("reason_unexpected"),
                "note": "",
            }
        except ValueError:
            logger.error(f"Profile key save failed ({field}): invalid value.")
            return {
                "stored": False,
                "label": label,
                "reason": self._t("reason_unexpected"),
                "note": "",
            }
        except ProfileKeyStoreError as exc:
            code = str(getattr(exc, "code", ""))
            logger.error(f"Profile key save failed ({field}): {code or 'unknown'}")
            if code == "encryption_unavailable":
                reason = self._t("reason_no_encryption_host")
            else:
                reason = self._t("reason_store_failed")
            return {"stored": False, "label": label, "reason": reason, "note": ""}
        except RuntimeError:
            logger.error(f"Profile key save failed ({field}): runtime error.")
            return {
                "stored": False,
                "label": label,
                "reason": self._t("reason_unexpected"),
                "note": "",
            }
        return {"stored": True, "label": label, "reason": "", "note": note}

    async def _delete_message(self, update: Any) -> None:
        message = getattr(update, "message", None)
        chat_id = getattr(message, "chat_id", None) if message is not None else None
        message_id = getattr(message, "message_id", None) if message is not None else None
        if chat_id is None or message_id is None:
            return
        bot = getattr(self.handler.application, "bot", None)
        if bot is None:
            return
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except (TimedOut, RetryAfter, Forbidden, BadRequest) as exc:
            logger.warning(f"Secret message deletion failed: {exc}")
            await self._send_to(
                message,
                self._t("delete_failed"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
        except (TypeError, ValueError, OSError, RuntimeError) as exc:
            logger.warning(f"Secret message deletion failed: {exc}")

    async def delete_key(
        self,
        update: Any,
        context: Any,
        exchange_id: str,
        environment: str,
        field: str,
        confirmed: bool,
    ) -> None:
        await self._answer(update, "")
        spec = self._spec(exchange_id)
        if spec is None or field not in EXCHANGE_FIELDS:
            await self._edit(
                update,
                self._t("unknown_field"),
                InlineKeyboardMarkup([self._nav("pf:menu")]),
            )
            return
        if environment not in environments_for(spec):
            await self._edit(
                update,
                self._t("no_sandbox"),
                InlineKeyboardMarkup([self._nav(f"pf:venue:{exchange_id}:1")]),
            )
            return
        if not confirmed:
            rows = [
                [
                    profile_button(
                        self._t("button_delete_key"),
                        f"pf:delkey:{exchange_id}:{environment}:{field}:confirm",
                    )
                ],
                [
                    profile_button(
                        self._t("button_cancel"),
                        f"pf:env:{exchange_id}:{environment}",
                    )
                ],
            ]
            await self._edit(
                update,
                f"{self._crumb(self._t('menu_exchange_keys'), spec.display_name, self._environment_label(environment), field)}\n"
                f"{self._t('delete_key_question', field=field, exchange_id=exchange_id, environment=self._environment_label(environment))}",
                InlineKeyboardMarkup(rows),
            )
            return
        note = self._attestation_note(exchange_id)
        self.store.delete_exchange_value(exchange_id, environment, field)
        self.service.drop_venue_state(exchange_id)
        logger.info(f"Profile exchange key deleted for {exchange_id}.")
        text = self._t("key_deleted")
        if note:
            text = f"{text}\n{note}"
        await self._edit(
            update,
            self._screen(text),
            InlineKeyboardMarkup([self._nav(f"pf:env:{exchange_id}:{environment}")]),
        )

    def _spec(self, exchange_id: str):
        for spec in EXCHANGE_REGISTRY:
            if spec.exchange_id == exchange_id:
                return spec
        return None
