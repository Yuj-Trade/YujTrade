import json
import re
import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, RetryAfter, TimedOut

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
    RUNTIME_PROFILE_KEYS,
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

RISK_REASON_LIMITS = {
    "risk_per_trade_pct": "risk per trade",
    "max_leverage": "leverage",
    "max_portfolio_exposure_pct": "portfolio exposure",
    "max_single_position_pct": "single position",
    "max_daily_loss_pct": "daily loss",
    "max_concurrent_positions": "concurrent positions",
    "kelly_fraction": "Kelly fraction",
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


def _nav(parent_callback: str) -> list[InlineKeyboardButton]:
    return [profile_button("Back", parent_callback), profile_button("Home", "pf:menu")]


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
            ("General", "pf:section:general"),
            ("Risk", "pf:section:risk"),
            ("Stop and target", "pf:section:stop_target"),
            ("Analysis", "pf:section:analysis"),
            ("Notifications and schedule", "pf:section:notifications"),
            ("Paper and costs", "pf:section:paper"),
            ("Reporting", "pf:section:reporting"),
            ("Exchange keys", "pf:section:exchange_keys"),
            ("Service keys", "pf:section:service_keys"),
            ("Dashboard", "pf:dashboard"),
            ("Setup wizard", "pf:wizard:start"),
            ("History", "pf:history"),
            ("Backup", "pf:export"),
            ("Reset to defaults", "pf:resetall"),
        ]
        for index in range(0, len(pairs), 2):
            chunk = pairs[index : index + 2]
            rows.append(
                [profile_button(label, callback) for label, callback in chunk]
            )
        await self._edit(update, "Profile menu. Pick a section.", InlineKeyboardMarkup(rows))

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
                        f"{entry.label}: {self._display(entry)}",
                        f"pf:value:{entry.key}",
                    )
                ]
            )
        if section_id == SECTION_RISK:
            rows.append([profile_button(f"Preset: {self._risk_preset()}", "pf:menu")])
            for name in ("conservative", "balanced", "aggressive"):
                rows.append(
                    [profile_button(name.title(), f"pf:preset:risk:{name}")]
                )
        if section_id == SECTION_ANALYSIS:
            rows.append([profile_button(f"Strictness: {self._strictness_preset()}", "pf:menu")])
            for name in ("relaxed", "standard", "strict"):
                rows.append([profile_button(name.title(), f"pf:preset:strictness:{name}")])
        if section_id == SECTION_STOP_TARGET:
            rows.append([profile_button(await self._stop_preview(), "pf:menu")])
        if section_id == SECTION_NOTIFICATIONS:
            rows.append([profile_button(self._mute_state(), "pf:menu")])
            for label, code in (
                ("Mute 1 hour", "1"),
                ("Mute 6 hours", "6"),
                ("Mute 24 hours", "24"),
                ("Unmute", "off"),
            ):
                rows.append([profile_button(label, f"pf:mute:{code}")])
        if section_id not in (SECTION_EXCHANGE_KEYS, SECTION_SERVICE_KEYS):
            rows.append(
                [profile_button("Reset this section", f"pf:sectionreset:{section_id}")]
            )
        rows.append(_nav("pf:menu"))
        await self._edit(update, "Choose a setting.", InlineKeyboardMarkup(rows))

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
                return "Stop ≈ not available"
            stop_percent = estimate
            target_percent = stop_percent * float(self.service.current("target_min_rr_base"))
        ratio = (
            f"Target to stop ratio ≈ {target_percent / stop_percent:.2f}"
            if stop_percent
            else "Target to stop ratio ≈ not available"
        )
        if mode == "percent":
            return (
                f"Stop ≈ {stop_percent:g}%, target ≈ {target_percent:g}% (fixed percent)\n"
                f"{ratio}"
            )
        return f"Stop ≈ {stop_percent:.2f}%\n{ratio}"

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
            return "Muted until: not muted"
        return f"Muted until: {until}"

    def _display(self, entry: Any) -> str:
        if entry is None:
            return ""
        return format_value(entry, self.service.current(entry.key))

    def _is_default(self, entry: Any) -> bool:
        return self.service.is_default(entry.key)

    async def value(self, update: Any, context: Any, key: str) -> None:
        await self._answer(update, "")
        entry = get_entry(key)
        if entry is None or is_operator_only(key):
            await self._edit(
                update,
                "That setting is not personalizable.",
                InlineKeyboardMarkup([_nav("pf:menu")]),
            )
            return
        rows: list[list[InlineKeyboardButton]] = []
        if key == "schedule_hour":
            for choice in ("*/1", "*/2", "*/4", "*/6", "*/12", "*/24"):
                rows.append(
                    [profile_button(choice, f"pf:choice:schedule_hour:{choice}")]
                )
            rows.append([profile_button("Send custom", "pf:set:schedule_hour")])
        elif entry.kind == KIND_CHOICE:
            current = self.service.current(key)
            for choice in entry.choices:
                mark = " ✅" if str(choice) == str(current) else ""
                rows.append(
                    [profile_button(f"{choice}{mark}", f"pf:choice:{entry.key}:{choice}")]
                )
        elif entry.kind == KIND_BOOL:
            rows.append(
                [
                    profile_button("On", f"pf:choice:{entry.key}:true"),
                    profile_button("Off", f"pf:choice:{entry.key}:false"),
                ]
            )
        elif entry.kind == KIND_LIST:
            for choice in entry.choices:
                current = [str(item) for item in (self.service.current(key) or [])]
                mark = " ✅" if str(choice) in current else ""
                rows.append(
                    [
                        profile_button(
                            f"{choice}{mark}", f"pf:toggle:{entry.key}:{choice}"
                        )
                    ]
                )
            if key == "outcome_notification_timeframes":
                rows.append([profile_button("All timeframes", f"pf:listall:{key}")])
        elif entry.kind == KIND_MAP:
            current = self.service.current(key) or {}
            for choice in entry.choices:
                value = current.get(str(choice), 0)
                rows.append(
                    [
                        profile_button(
                            f"{choice}: {value:g} −", f"pf:mapstep:{key}:{choice}:-"
                        ),
                        profile_button("+", f"pf:mapstep:{key}:{choice}:+"),
                    ]
                )
            rows.append([profile_button("Send all values", f"pf:set:{key}")])
        elif entry.kind in (KIND_FLOAT, KIND_INT):
            rows.append(
                [
                    profile_button("−", f"pf:step:{entry.key}:-"),
                    profile_button("+", f"pf:step:{entry.key}:+"),
                ]
            )
            rows.append([profile_button("Send exact value", f"pf:set:{key}")])
        else:
            rows.append([profile_button("Send the value", f"pf:set:{key}")])
        if not is_runtime_key(key):
            rows.append([profile_button("Reset to default", f"pf:reset:{key}")])
            rows.append([profile_button("Help", f"pf:help:{key}")])
        rows.append(_nav(f"pf:section:{entry.section}"))
        note = "default" if self._is_default(entry) else "changed"
        prompt = (
            f"{entry.label}\nCurrent: {self._display(entry)} ({note})\n{self._range_text(entry)}"
        )
        await self._edit(update, prompt, InlineKeyboardMarkup(rows))

    def _range_text(self, entry: Any) -> str:
        if entry.kind == KIND_CHOICE:
            return "Allowed: " + ", ".join(str(choice) for choice in entry.choices)
        if entry.kind == KIND_BOOL:
            return "Allowed: on, off"
        if entry.kind == KIND_LIST:
            allowed = ", ".join(str(choice) for choice in entry.choices)
            return f"Allowed: {allowed}, comma separated"
        if entry.kind == KIND_MAP:
            allowed = ", ".join(str(choice) for choice in entry.choices)
            return f"Allowed keys: {allowed}. Send {{timeframe: number}}"
        if entry.minimum is not None and entry.maximum is not None:
            return f"Range {entry.minimum:g} to {entry.maximum:g}"
        if entry.minimum is not None:
            return f"Minimum {entry.minimum:g}"
        if entry.maximum is not None:
            return f"Maximum {entry.maximum:g}"
        return "Send the new value"

    def _current_values(self) -> dict[str, Any]:
        return {
            entry.key: self.service.current(entry.key)
            for entry in ALL_ENTRIES
            if not is_runtime_key(entry.key)
        }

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
            label = RISK_REASON_LIMITS.get(key, key)
            reasons.append(f"{label} above the safe limit")
        reasons.extend(warnings)
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data["profile_confirm"] = {
            "changes": changes,
            "source": source,
            "back": back_callback,
            "expires_at": time.monotonic() + PENDING_INPUT_SECONDS,
        }
        rows = [
            [profile_button("Save anyway", "pf:confirm:yes")],
            [profile_button("Cancel", "pf:confirm:no")],
            _nav(back_callback),
        ]
        await self._edit(
            update,
            "Check before saving.\n" + "\n".join(f"• {reason}" for reason in reasons),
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
        errors: list[str] = []
        for key, value in changes.items():
            ok, error, note = self.service.save(key, value, source=source)
            if not ok:
                errors.append(f"{key}: {error}")
                continue
            logger.info(f"Profile setting {key} updated ({note}).")
            notes.append(note)
        text = "Saved."
        if notes and all(note == RESTART_NOTE for note in notes):
            text = f"Saved ({RESTART_NOTE})."
        elif notes:
            text = f"Saved ({APPLIED_NOTE})."
        if errors:
            text = f"{text}\n" + "\n".join(errors)
        rows = [_nav(back_callback)]
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def confirm_changes(self, update: Any, context: Any, answer: str) -> None:
        chat_data = getattr(context, "chat_data", None) or {}
        pending = chat_data.get("profile_confirm")
        if answer != "yes" or not isinstance(pending, dict):
            chat_data.pop("profile_confirm", None)
            back = pending.get("back", "pf:menu") if isinstance(pending, dict) else "pf:menu"
            await self._answer(update, "Cancelled.")
            await self._edit(update, "Cancelled.", InlineKeyboardMarkup([_nav(back)]))
            return
        if time.monotonic() > float(pending.get("expires_at", 0)):
            chat_data.pop("profile_confirm", None)
            await self._answer(update, "Expired.")
            await self._edit(
                update,
                "Input expired. Open the profile menu and try again.",
                InlineKeyboardMarkup([_nav(pending.get("back", "pf:menu"))]),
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
            await self._answer(update, "Not personalizable.")
            return
        await self.propose(update, context, {key: choice}, "choice", f"pf:value:{key}")

    async def ask(self, update: Any, context: Any, key: str) -> None:
        entry = get_entry(key)
        if entry is None or is_operator_only(key):
            await self._answer(update, "Not personalizable.")
            return
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data["profile_pending"] = {
            "mode": "setting",
            "key": key,
            "expires_at": time.monotonic() + PENDING_INPUT_SECONDS,
        }
        await self._answer(update, "Send the new value.")
        rows = [[profile_button("Cancel", "pf:cancel")]]
        text = (
            f"Send the new value for {entry.label} "
            f"within {PENDING_INPUT_SECONDS} seconds.\n{self._range_text(entry)}"
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def cancel(self, update: Any, context: Any) -> None:
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data.pop("profile_pending", None)
        chat_data.pop("profile_confirm", None)
        chat_data.pop("profile_wizard", None)
        await self._answer(update, "Cancelled.")
        await self.menu(update, context)

    async def reset(self, update: Any, context: Any, key: str) -> None:
        entry = get_entry(key)
        if entry is None or is_runtime_key(key):
            await self._answer(update, "Not personalizable.")
            return
        ok, error, note = self.service.reset(key)
        await self._answer(update, error or note)
        if ok:
            logger.info(f"Profile setting {key} reset ({note}).")
            await self.value(update, context, key)
            return
        await self._edit(update, error, InlineKeyboardMarkup([_nav("pf:menu")]))

    async def reset_all(self, update: Any, context: Any, confirmed: bool) -> None:
        await self._answer(update, "")
        if not confirmed:
            rows = [
                [profile_button("Reset everything to defaults", "pf:resetall:confirm")],
                [profile_button("Cancel", "pf:menu")],
            ]
            await self._edit(
                update, "Reset every profile value to its default?", InlineKeyboardMarkup(rows)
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
        text = "Defaults restored."
        if restart_needed:
            text = f"{text} Some values apply after restart."
        await self._edit(update, text, InlineKeyboardMarkup([_nav("pf:menu")]))

    async def section_reset(
        self, update: Any, context: Any, section_id: str, confirmed: bool
    ) -> None:
        if section_id in (SECTION_EXCHANGE_KEYS, SECTION_SERVICE_KEYS):
            await self._answer(update, "Keys are managed per venue.")
            return
        if not confirmed:
            rows = [
                [profile_button("Reset this section", f"pf:sectionreset:{section_id}:confirm")],
                [profile_button("Cancel", f"pf:section:{section_id}")],
            ]
            await self._edit(
                update, "Reset every value in this section?", InlineKeyboardMarkup(rows)
            )
            return
        restart_needed = False
        for entry in entries_for_section(section_id):
            if is_runtime_key(entry.key):
                continue
            _, _, note = self.service.reset(entry.key)
            if note == RESTART_NOTE:
                restart_needed = True
        text = "Section restored."
        if restart_needed:
            text = f"{text} Some values apply after restart."
        await self._edit(update, text, InlineKeyboardMarkup([_nav(f"pf:section:{section_id}")]))

    async def step_value(self, update: Any, context: Any, key: str, direction: str) -> None:
        entry = get_entry(key)
        if entry is None or entry.kind not in (KIND_FLOAT, KIND_INT):
            await self._answer(update, "Not steppable.")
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
            await self._answer(update, "Already at the limit.")
            return
        value: Any = int(target) if entry.kind == KIND_INT else float(target)
        await self.propose(update, context, {key: value}, "step", f"pf:value:{key}")

    async def toggle_value(self, update: Any, context: Any, key: str, choice: str) -> None:
        entry = get_entry(key)
        if entry is None or entry.kind != KIND_LIST:
            await self._answer(update, "Not a list setting.")
            return
        current = [str(item) for item in (self.service.current(key) or [])]
        if str(choice) in current:
            current = [item for item in current if item != str(choice)]
        else:
            current.append(str(choice))
        ordered = [str(item) for item in entry.choices if str(item) in current]
        if not ordered and key in ("full_analyze_timeframes", "outcome_notification_kinds"):
            await self._answer(update, "Keep at least one option.")
            return
        await self.propose(update, context, {key: ordered}, "toggle", f"pf:value:{key}")

    async def list_all(self, update: Any, context: Any, key: str) -> None:
        entry = get_entry(key)
        if entry is None or entry.kind != KIND_LIST:
            await self._answer(update, "Not a list setting.")
            return
        await self.propose(update, context, {key: []}, "listall", f"pf:value:{key}")

    async def map_step(
        self, update: Any, context: Any, key: str, timeframe: str, direction: str
    ) -> None:
        entry = get_entry(key)
        if entry is None or entry.kind != KIND_MAP:
            await self._answer(update, "Not a map setting.")
            return
        current = dict(self.service.current(key) or {})
        value = float(current.get(str(timeframe), 0.0))
        value = value + 1.0 if direction == "+" else value - 1.0
        value = max(0.0, min(100.0, value))
        current[str(timeframe)] = value
        await self.propose(update, context, {key: current}, "mapstep", f"pf:value:{key}")

    async def preset(self, update: Any, context: Any, group: str, name: str) -> None:
        ok, error, note = self.service.apply_preset(group, name)
        await self._answer(update, error or note)
        section = SECTION_RISK if group == "risk" else SECTION_ANALYSIS
        await self.section(update, context, section)

    async def mute(self, update: Any, context: Any, code: str) -> None:
        from datetime import UTC, datetime, timedelta

        if code == "off":
            ok, error, note = self.service.reset("notifications_muted_until")
            await self._answer(update, error or note)
        else:
            hours = int(code)
            until = datetime.now(UTC) + timedelta(hours=hours)
            ok, error, note = self.service.save(
                "notifications_muted_until", until.isoformat(), source="mute"
            )
            await self._answer(update, error or note)
        await self.section(update, context, SECTION_NOTIFICATIONS)

    async def dashboard(self, update: Any, context: Any) -> None:
        await self._answer(update, "")
        lines = [
            f"Risk preset: {self._risk_preset()}",
            f"Strictness preset: {self._strictness_preset()}",
        ]
        enabled = bool(self.service.current("quiet_hours_enabled"))
        if enabled:
            start = int(self.service.current("quiet_hours_start"))
            end = int(self.service.current("quiet_hours_end"))
            zone = str(self.service.current("quiet_hours_timezone"))
            lines.append(f"Quiet hours: on, {start}:00 to {end}:00 ({zone})")
        else:
            lines.append("Quiet hours: off")
        lines.append(self._mute_state())
        digest = int(self.service.current("daily_digest_hour"))
        lines.append(f"Digest hour: {digest if digest >= 0 else 'off'}")
        scheduled = bool(self.service.current("enable_scheduled_analysis"))
        lines.append(f"Scheduled analysis: {'on' if scheduled else 'off'}")
        if digest >= 0 and not scheduled:
            lines.append("Warning: the digest is on but the scheduled analysis loop is off.")
        venues = self.visible_venues()
        complete = sum(
            1 for spec in venues if self._venue_complete(spec, "live")
        )
        lines.append(f"Venues with complete live keys: {complete} of {len(venues)}")
        attested = [
            str(item)
            for item in (self.handler.config_manager.get("exchange_attested_keys", []) or [])
        ]
        lines.append(f"Attested venues: {', '.join(attested) if attested else 'none'}")
        set_keys = sum(1 for name in PROVIDER_KEY_NAMES if self.store.has_provider_value(name))
        lines.append(f"Service keys set: {set_keys} of {len(PROVIDER_KEY_NAMES)}")
        pending = self.service.pending_restart()
        if pending:
            labels = ", ".join(entry.label for entry in pending)
            lines.append(f"Applies after restart: {labels}")
        history = self.service.history(1)
        if history:
            item = history[0]
            entry = get_entry(str(item.get("key", "")))
            label = entry.label if entry is not None else str(item.get("key", ""))
            old = self._history_value(entry, item.get("old"))
            new = self._history_value(entry, item.get("new"))
            lines.append(f"Last change: {label}: {old} -> {new} ({item.get('source', '')})")
        rows = [
            [profile_button("History", "pf:history")],
            [profile_button("Exchange keys", "pf:section:exchange_keys")],
            _nav("pf:menu"),
        ]
        await self._edit(update, "\n".join(lines), InlineKeyboardMarkup(rows))

    def _venue_complete(self, spec: Any, environment: str) -> bool:
        return all(
            self.store.has_exchange_value(spec.exchange_id, environment, field)
            for field in venue_fields(spec)
        )

    async def history_screen(self, update: Any, context: Any) -> None:
        await self._answer(update, "")
        lines = []
        for item in self.service.history(10):
            entry = get_entry(str(item.get("key", "")))
            label = entry.label if entry is not None else str(item.get("key", ""))
            old = self._history_value(entry, item.get("old"))
            new = self._history_value(entry, item.get("new"))
            stamp = str(item.get("at", ""))[:16].replace("T", " ")
            lines.append(f"{stamp} · {label}: {old} -> {new} ({item.get('source', '')})")
        text = "\n".join(lines) if lines else "No changes recorded yet."
        rows = [[profile_button("Undo last change", "pf:undo")], _nav("pf:menu")]
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def undo(self, update: Any, context: Any, confirmed: bool) -> None:
        if not confirmed:
            rows = [
                [profile_button("Undo last change", "pf:undo:confirm")],
                [profile_button("Cancel", "pf:menu")],
            ]
            await self._edit(update, "Undo the last change?", InlineKeyboardMarkup(rows))
            return
        ok, error, note = self.service.undo_last()
        await self._answer(update, error or note)
        text = error if not ok else f"Undone ({note})."
        await self._edit(update, text, InlineKeyboardMarkup([_nav("pf:history")]))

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
                "Too long to export in one message.",
                InlineKeyboardMarkup([_nav("pf:menu")]),
            )
            return
        from app.telegram_bot import escape_code_span, escape_markdown_v2

        intro = escape_markdown_v2("Profile backup. Send it back with Profile > Backup > Import.")
        body = escape_code_span(text)
        await self._send_formatted(update, f"{intro}\n```\n{body}\n```")

    async def ask_import(self, update: Any, context: Any) -> None:
        chat_data = getattr(context, "chat_data", None) or {}
        chat_data["profile_pending"] = {
            "mode": "import",
            "expires_at": time.monotonic() + PENDING_INPUT_SECONDS,
        }
        await self._answer(update, "Send the backup JSON.")
        rows = [[profile_button("Cancel", "pf:cancel")]]
        text = (
            "Send the backup JSON within "
            f"{PENDING_INPUT_SECONDS} seconds. Secrets and operator keys are never imported."
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def import_values(self, update: Any, context: Any, raw: str) -> None:
        message = getattr(update, "message", None)
        if len(raw) > 8000:
            await self._send_to(
                message, "Backup is too long.", InlineKeyboardMarkup([_nav("pf:menu")])
            )
            return
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            await self._send_to(
                message, "Backup is not valid JSON.", InlineKeyboardMarkup([_nav("pf:menu")])
            )
            return
        if not isinstance(payload, dict):
            await self._send_to(
                message, "Backup is not an object.", InlineKeyboardMarkup([_nav("pf:menu")])
            )
            return
        pairs: list[tuple[str, Any]] = []
        skipped: list[str] = []
        errors: list[str] = []
        current = self._current_values()
        risky = risk_raising_keys(payload)
        if risky:
            skipped.append("needs confirmation: " + ", ".join(risky))
        for key, value in payload.items():
            name = str(key)
            if is_runtime_key(name):
                skipped.append(f"{name} is runtime state")
                continue
            if get_entry(name) is None:
                skipped.append(f"{name} is unknown")
                continue
            if is_operator_only(name):
                skipped.append(f"{name} is operator-only")
                continue
            message_text = self.service.validate(name, value)
            if message_text:
                errors.append(f"{name}: {message_text}")
                continue
            current[name] = value
        warnings = cross_field_warnings(current)
        if warnings:
            skipped.extend(warnings)
        for key, value in payload.items():
            name = str(key)
            if name in [item.split(" ")[0] for item in skipped if item.startswith(name + " ")]:
                continue
            if get_entry(name) is None or is_operator_only(name) or is_runtime_key(name):
                continue
            pairs.append((name, value))
        import_errors = self.service.import_values(pairs)
        errors.extend(import_errors)
        text = f"Imported {len(pairs) - len(import_errors)}. Skipped {len(skipped)}: "
        text += ", ".join(skipped) if skipped else "none"
        if errors:
            text = f"{text}. Errors: {', '.join(errors)}"
        await self._send_to(message, text, InlineKeyboardMarkup([_nav("pf:menu")]))

    async def help_screen(self, update: Any, context: Any, key: str) -> None:
        await self._answer(update, "")
        entry = get_entry(key)
        if entry is None:
            await self._edit(update, "Unknown setting.", InlineKeyboardMarkup([_nav("pf:menu")]))
            return
        from config.profile_schema import HELP_EN

        text = HELP_EN.get(key, "No help for this setting.")
        await self._edit(
            update,
            f"{entry.label}\n{text}",
            InlineKeyboardMarkup([_nav(f"pf:value:{key}")]),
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
            await self._answer(update, "Setup finished.")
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

    async def _wizard_step(self, update: Any, context: Any, step: int) -> None:
        if step == 0:
            rows = [
                [
                    profile_button("English", "pf:choice:ui_language:en"),
                    profile_button("?????", "pf:choice:ui_language:fa"),
                ],
                [
                    profile_button("Next", "pf:wizard:next"),
                    profile_button("Skip", "pf:wizard:skip"),
                ],
            ]
            await self._edit(update, "Step 1 of 7. Language.", InlineKeyboardMarkup(rows))
            return
        if step == 1:
            rows = [
                [profile_button("Conservative", "pf:preset:risk:conservative")],
                [profile_button("Balanced", "pf:preset:risk:balanced")],
                [profile_button("Aggressive", "pf:preset:risk:aggressive")],
                [
                    profile_button("Next", "pf:wizard:next"),
                    profile_button("Skip", "pf:wizard:skip"),
                ],
            ]
            await self._edit(update, "Step 2 of 7. Risk preset.", InlineKeyboardMarkup(rows))
            return
        if step == 2:
            rows = [
                [profile_button("Relaxed", "pf:preset:strictness:relaxed")],
                [profile_button("Standard", "pf:preset:strictness:standard")],
                [profile_button("Strict", "pf:preset:strictness:strict")],
                [
                    profile_button("Next", "pf:wizard:next"),
                    profile_button("Skip", "pf:wizard:skip"),
                ],
            ]
            await self._edit(update, "Step 3 of 7. Signal strictness.", InlineKeyboardMarkup(rows))
            return
        if step == 3:
            rows = []
            current = [
                str(item)
                for item in (self.service.current("full_analyze_timeframes") or [])
            ]
            for choice in TIME_FRAMES:
                mark = " ?" if str(choice) in current else ""
                rows.append(
                    [
                        profile_button(
                            f"{choice}{mark}",
                            f"pf:toggle:full_analyze_timeframes:{choice}",
                        )
                    ]
                )
            rows.append(
                [
                    profile_button("Next", "pf:wizard:next"),
                    profile_button("Skip", "pf:wizard:skip"),
                ]
            )
            await self._edit(
                update, "Step 4 of 7. Full analysis timeframes.", InlineKeyboardMarkup(rows)
            )
            return
        if step == 4:
            rows = [
                [
                    profile_button("Quiet hours on", "pf:choice:quiet_hours_enabled:true"),
                    profile_button("Quiet hours off", "pf:choice:quiet_hours_enabled:false"),
                ],
            ]
            for hour in DIGEST_HOUR_CHOICES:
                label = "Digest off" if hour < 0 else f"Digest {hour}:00"
                rows.append([profile_button(label, f"pf:choice:daily_digest_hour:{hour}")])
            rows.append(
                [
                    profile_button("Next", "pf:wizard:next"),
                    profile_button("Skip", "pf:wizard:skip"),
                ]
            )
            await self._edit(
                update, "Step 5 of 7. Quiet hours and digest.", InlineKeyboardMarkup(rows)
            )
            return
        if step == 5:
            rows = [
                [profile_button("Exchange keys", "pf:section:exchange_keys")],
                [
                    profile_button("Next", "pf:wizard:next"),
                    profile_button("Skip", "pf:wizard:skip"),
                ],
            ]
            await self._edit(
                update,
                "Step 6 of 7. Exchange keys are optional.",
                InlineKeyboardMarkup(rows),
            )
            return
        if step == 6:
            lines = ["Step 7 of 7. Review."]
            lines.append(f"Risk preset: {self._risk_preset()}")
            lines.append(f"Strictness preset: {self._strictness_preset()}")
            lines.append(self._mute_state())
            pending = self.service.pending_restart()
            if pending:
                labels = ", ".join(entry.label for entry in pending)
                lines.append(f"Applies after restart: {labels}")
            rows = [
                [profile_button("Done", "pf:wizard:done")],
                [profile_button("Back", "pf:wizard:back")],
            ]
            await self._edit(update, "\n".join(lines), InlineKeyboardMarkup(rows))
            return
        rows = [[profile_button("Done", "pf:wizard:done")]]
        await self._edit(update, "Setup complete.", InlineKeyboardMarkup(rows))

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
        return (
            f"Attestation for {exchange_id} was reset. "
            "Live stays blocked until the operator attests it again."
        )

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
                        f"{spec.display_name} ({spec.exchange_id})",
                        f"pf:venue:{spec.exchange_id}:{number}",
                    )
                ]
            )
        if start + VENUES_PER_PAGE < len(venues):
            rows.append([profile_button("Next page", f"pf:venue:list:{number + 1}")])
        if number > 1:
            rows.append([profile_button("Previous page", f"pf:venue:list:{number - 1}")])
        rows.append(_nav("pf:menu"))
        text = (
            f"Exchange keys. Access profile: {self._access_profile()}. "
            f"Hidden by profile: {hidden}."
        )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def venue(self, update: Any, context: Any, exchange_id: str, page: str) -> None:
        await self._answer(update, "")
        if exchange_id == "list":
            await self.venues(update, context, page)
            return
        spec = self._spec(exchange_id)
        if spec is None:
            await self._edit(update, "Unknown venue.", InlineKeyboardMarkup([_nav("pf:menu")]))
            return
        rows = []
        for environment in environments_for(spec):
            rows.append(
                [
                    profile_button(
                        environment.title(),
                        f"pf:env:{spec.exchange_id}:{environment}",
                    )
                ]
            )
        rows.append([profile_button("Back", f"pf:venue:list:1")])
        rows.append(_nav("pf:menu"))
        await self._edit(
            update, f"{spec.display_name}. Pick the environment.", InlineKeyboardMarkup(rows)
        )

    async def environment(
        self, update: Any, context: Any, exchange_id: str, environment: str
    ) -> None:
        await self._answer(update, "")
        spec = self._spec(exchange_id)
        if spec is None or environment not in environments_for(spec):
            await self._edit(
                update,
                "Unknown venue or environment.",
                InlineKeyboardMarkup([_nav("pf:venue:list:1")]),
            )
            return
        rows = []
        for field in venue_fields(spec):
            stored = self.store.has_exchange_value(exchange_id, environment, field)
            status = "set" if stored else "missing"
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
                [profile_button("Verify keys", f"pf:verify:{spec.exchange_id}:{environment}")]
            )
        rows.append([profile_button("Back", f"pf:venue:{exchange_id}:1")])
        rows.append(_nav("pf:menu"))
        await self._edit(
            update, f"{spec.display_name} {environment} keys.", InlineKeyboardMarkup(rows)
        )

    async def verify(self, update: Any, context: Any, exchange_id: str, environment: str) -> None:
        import asyncio

        await self._answer(update, "")
        spec = self._spec(exchange_id)
        if spec is None or environment not in environments_for(spec):
            await self._edit(
                update,
                "Unknown venue or environment.",
                InlineKeyboardMarkup([_nav("pf:menu")]),
            )
            return
        if not getattr(spec, "permission_endpoint", None):
            await self._edit(
                update,
                "Automatic check is not available for this venue.",
                InlineKeyboardMarkup([_nav(f"pf:env:{exchange_id}:{environment}")]),
            )
            return
        service = getattr(self.handler.trading_service, "exchange_service", None)
        check = getattr(service, "permission_check", None)
        if check is None:
            await self._edit(
                update,
                "Verification is not available right now.",
                InlineKeyboardMarkup([_nav(f"pf:env:{exchange_id}:{environment}")]),
            )
            return
        try:
            ok = await asyncio.wait_for(check(spec), timeout=20.0)
        except TimeoutError:
            await self._edit(
                update,
                "Verification timed out.",
                InlineKeyboardMarkup([_nav(f"pf:env:{exchange_id}:{environment}")]),
            )
            return
        except Exception as exc:
            logger.warning(f"Key verification failed for {exchange_id}: {exc}")
            await self._edit(
                update,
                "Verification is not available right now.",
                InlineKeyboardMarkup([_nav(f"pf:env:{exchange_id}:{environment}")]),
            )
            return
        text = (
            "Verified"
            if ok
            else "Not verified. Check the key permissions and the access profile."
        )
        rows = [
            [profile_button("Back", f"pf:env:{exchange_id}:{environment}")]
        ]
        rows.append(_nav("pf:menu"))
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def field(
        self, update: Any, context: Any, exchange_id: str, environment: str, field: str
    ) -> None:
        await self._answer(update, "")
        spec = self._spec(exchange_id)
        if spec is None or field not in EXCHANGE_FIELDS:
            await self._edit(
                update,
                "Unknown key field.",
                InlineKeyboardMarkup([_nav("pf:venue:list:1")]),
            )
            return
        if environment not in environments_for(spec):
            await self._edit(
                update,
                "This venue has no sandbox account.",
                InlineKeyboardMarkup([_nav(f"pf:venue:{exchange_id}:1")]),
            )
            return
        stored = self.store.has_exchange_value(exchange_id, environment, field)
        rows = [
            [profile_button("Send the key now", f"pf:setkey:{exchange_id}:{environment}:{field}")],
            [profile_button("Back", f"pf:env:{exchange_id}:{environment}")],
            _nav("pf:menu"),
        ]
        status = "set" if stored else "missing"
        if environment == "live":
            text = (
                f"{spec.display_name} {environment} {field}\nStatus: {status}\n"
                "Storing live keys does not enable live trading. The operator controls "
                "live trading. Create keys with trading permission only and never enable "
                "withdrawal."
            )
        else:
            text = (
                f"{spec.display_name} {environment} {field}\nStatus: {status}\n"
                "Sandbox keys are used only for sandbox testing."
            )
        await self._edit(update, text, InlineKeyboardMarkup(rows))

    async def service_keys(self, update: Any, context: Any) -> None:
        rows = []
        for entry in entries_for_section(SECTION_SERVICE_KEYS):
            rows.append(
                [
                    profile_button(
                        f"{entry.label}: {self._display(entry)}",
                        f"pf:value:{entry.key}",
                    )
                ]
            )
        for name in PROVIDER_KEY_NAMES:
            stored = self.store.has_provider_value(name)
            rows.append(
                [
                    profile_button(
                        f"{name}: {'set' if stored else 'missing'}",
                        f"pf:provider:{name}",
                    )
                ]
            )
        rows.append(_nav("pf:menu"))
        await self._edit(update, "Service keys. All are optional.", InlineKeyboardMarkup(rows))

    async def provider(self, update: Any, context: Any, name: str) -> None:
        await self._answer(update, "")
        if name not in PROVIDER_KEY_NAMES:
            await self._edit(
                update,
                "Unknown service key.",
                InlineKeyboardMarkup([_nav("pf:menu")]),
            )
            return
        stored = self.store.has_provider_value(name)
        rows = [
            [profile_button("Send the key now", f"pf:setprovider:{name}")],
            [profile_button("Delete this key", f"pf:delprovider:{name}")],
            [profile_button("Back", "pf:section:service_keys")],
            _nav("pf:menu"),
        ]
        status = "set" if stored else "missing"
        await self._edit(update, f"{name}\nStatus: {status} (optional)", InlineKeyboardMarkup(rows))

    async def delete_provider(self, update: Any, context: Any, name: str, confirmed: bool) -> None:
        await self._answer(update, "")
        if not confirmed:
            rows = [
                [profile_button("Delete this key", f"pf:delprovider:{name}:confirm")],
                [profile_button("Cancel", f"pf:provider:{name}")],
                _nav("pf:menu"),
            ]
            await self._edit(
                update, f"Delete {name} from the profile store?", InlineKeyboardMarkup(rows)
            )
            return
        self.store.delete_provider_value(name)
        self.service.rebuild_provider_fetchers()
        logger.info(f"Profile provider key deleted for {name}.")
        await self._edit(
            update, "Key deleted.", InlineKeyboardMarkup([_nav("pf:section:service_keys")])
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
            await self._answer(
                update, "No encryption password is available; the key cannot be stored."
            )
            return
        spec = self._spec(exchange_id)
        if kind != "provider" and (
            spec is None or environment not in environments_for(spec)
        ):
            await self._answer(update, "This venue has no sandbox account.")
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
        await self._answer(update, "Send the key now.")
        rows = [[profile_button("Cancel", "pf:cancel")]]
        await self._edit(
            update,
            f"Send the {field} now. The message is deleted after it is stored.",
            InlineKeyboardMarkup(rows),
        )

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
                    "Input expired. Open the profile menu and try again.",
                    InlineKeyboardMarkup([_nav("pf:menu")]),
                )
                return True
        elif looks_like_credential(text):
            await self._delete_message(update)
            await self._send_to(
                message,
                "That looks like an API key and was not stored, because no key was "
                "requested. The message was deleted. Use Profile > Exchange keys "
                "to store a key.",
                InlineKeyboardMarkup([_nav("pf:menu")]),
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
                    message_text,
                    InlineKeyboardMarkup([_nav(f"pf:value:{key}")]),
                )
                return True
            from config.profile_schema import parse_value

            accepted, value, _ = parse_value(entry, text)
            if not accepted:
                await self._send_to(
                    message,
                    "Invalid value.",
                    InlineKeyboardMarkup([_nav(f"pf:value:{key}")]),
                )
                return True
            await self.propose(update, context, {key: value}, "text", f"pf:value:{key}")
            return True
        stored = await self._store_secret(pending, text)
        reason = str(stored.get("reason", ""))
        if reason:
            reply = f"{stored['label']}: not saved. {reason}."
        else:
            note = stored.get("note", "")
            suffix = f" ({note})" if note else ""
            reply = (
                f"{stored['label']} status: "
                f"{'set' if stored['stored'] else 'missing'}{suffix}"
            )
        await self._send_to(message, reply, InlineKeyboardMarkup([_nav("pf:menu")]))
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
                "reason": "unexpected error; check the host logs",
                "note": "",
            }
        except ValueError:
            logger.error(f"Profile key save failed ({field}): invalid value.")
            return {
                "stored": False,
                "label": label,
                "reason": "unexpected error; check the host logs",
                "note": "",
            }
        except ProfileKeyStoreError as exc:
            code = str(getattr(exc, "code", ""))
            logger.error(f"Profile key save failed ({field}): {code or 'unknown'}")
            if code == "encryption_unavailable":
                reason = "encryption is not configured on the host; ask the operator"
            else:
                reason = "the key store could not be updated; check the host logs"
            return {"stored": False, "label": label, "reason": reason, "note": ""}
        except RuntimeError:
            logger.error(f"Profile key save failed ({field}): runtime error.")
            return {
                "stored": False,
                "label": label,
                "reason": "unexpected error; check the host logs",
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
                "Delete the message manually. The key stays saved.",
                InlineKeyboardMarkup([_nav("pf:menu")]),
            )
        except (TypeError, ValueError, OSError, RuntimeError) as exc:
            logger.warning(f"Secret message deletion failed: {exc}")
            await self._send_to(
                message,
                "Delete the message manually. The key stays saved.",
                InlineKeyboardMarkup([_nav("pf:menu")]),
            )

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
            await self._edit(update, "Unknown key field.", InlineKeyboardMarkup([_nav("pf:menu")]))
            return
        if environment not in environments_for(spec):
            await self._edit(
                update,
                "This venue has no sandbox account.",
                InlineKeyboardMarkup([_nav(f"pf:venue:{exchange_id}:1")]),
            )
            return
        if not confirmed:
            rows = [
                [
                    profile_button(
                        "Delete this key",
                        f"pf:delkey:{exchange_id}:{environment}:{field}:confirm",
                    )
                ],
                [profile_button("Cancel", f"pf:env:{exchange_id}:{environment}")],
                _nav("pf:menu"),
            ]
            await self._edit(
                update,
                f"Delete {field} for {exchange_id} {environment}?",
                InlineKeyboardMarkup(rows),
            )
            return
        note = self._attestation_note(exchange_id)
        self.store.delete_exchange_value(exchange_id, environment, field)
        self.service.drop_venue_state(exchange_id)
        logger.info(f"Profile exchange key deleted for {exchange_id}.")
        text = "Key deleted."
        if note:
            text = f"{text}\n{note}"
        await self._edit(
            update, text, InlineKeyboardMarkup([_nav(f"pf:env:{exchange_id}:{environment}")])
        )

    def _spec(self, exchange_id: str):
        for spec in EXCHANGE_REGISTRY:
            if spec.exchange_id == exchange_id:
                return spec
        return None
