import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from config.logger import logger
from config.profile_presets import RISK_PRESETS, STRICTNESS_PRESETS
from config.profile_schema import (
    ALL_ENTRIES,
    RUNTIME_PROFILE_KEYS,
    ProfileEntry,
    current_value,
    entries_for_section,
    get_entry,
    reset_profile_value,
    set_profile_value,
)
from trading.risk_manager import RISK_CONFIG_FIELDS

RESTART_NOTE = "applies after restart"
APPLIED_NOTE = "applied"

PROFILE_HISTORY_PATH = "runs/profile_history.json"
HISTORY_LIMIT = 50

PRESET_GROUPS: dict[str, dict[str, dict[str, Any]]] = {
    "risk": RISK_PRESETS,
    "strictness": STRICTNESS_PRESETS,
}


class ProfileService:
    def __init__(
        self,
        config_manager: Any,
        trading_service: Any = None,
        market_data_provider: Any = None,
        history_path: str | Path = PROFILE_HISTORY_PATH,
    ):
        self.config_manager = config_manager
        self.trading_service = trading_service
        self.market_data_provider = market_data_provider
        self.history_path = Path(history_path)
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        self._baseline = {
            entry.key: self.current(entry.key)
            for entry in ALL_ENTRIES
            if entry.restart
        }

    def entries(self, section: str) -> tuple[ProfileEntry, ...]:
        return entries_for_section(section)

    def current(self, key: str) -> Any:
        entry = get_entry(key)
        if entry is None:
            return None
        return current_value(self.config_manager, entry)

    def is_default(self, key: str) -> bool:
        entry = get_entry(key)
        if entry is None:
            return True
        return current_value(self.config_manager, entry) == entry.default

    def save_runtime(self, key: str, raw: Any) -> tuple[bool, str, str]:
        if not is_runtime_key(key):
            return False, "That setting is not runtime state.", ""
        ok, message = set_profile_value(self.config_manager, key, raw)
        if not ok:
            return False, message, ""
        return True, "", APPLIED_NOTE

    def validate(self, key: str, raw: Any) -> str:
        from config.profile_schema import parse_value

        entry = get_entry(key)
        if entry is None:
            return "Unknown profile setting."
        accepted, _value, message = parse_value(entry, raw)
        return "" if accepted else message

    def save(self, key: str, raw: Any, source: str = "text") -> tuple[bool, str, str]:
        entry = get_entry(key)
        if entry is None:
            return False, "Unknown profile setting.", ""
        previous = self.current(key)
        ok, message = set_profile_value(self.config_manager, key, raw)
        if not ok:
            return False, message, ""
        self._record_history(entry.key, previous, self.current(key), source)
        return True, "", self._apply(key)

    def reset(self, key: str, source: str = "reset") -> tuple[bool, str, str]:
        entry = get_entry(key)
        if entry is None:
            return False, "Unknown profile setting.", ""
        previous = self.current(key)
        ok, message = reset_profile_value(self.config_manager, key)
        if not ok:
            return False, message, ""
        self._record_history(entry.key, previous, self.current(key), source)
        return True, "", self._apply(key)

    def apply_preset(
        self, group: str, name: str, source: str = "preset"
    ) -> tuple[bool, str, str]:
        presets = PRESET_GROUPS.get(group)
        if presets is None:
            return False, "Unknown preset group.", ""
        if name not in presets:
            return False, "Unknown preset.", ""
        changes = presets[name]
        for key, raw in changes.items():
            message = self.validate(key, raw)
            if message:
                return False, message, ""
        restart_needed = False
        for key, raw in changes.items():
            previous = self.current(key)
            ok, message = set_profile_value(self.config_manager, key, raw)
            if not ok:
                return False, message, ""
            self._record_history(key, previous, self.current(key), source)
            if self._apply(key) == RESTART_NOTE:
                restart_needed = True
        return True, "", RESTART_NOTE if restart_needed else APPLIED_NOTE

    def import_values(self, pairs: list[tuple[str, Any]]) -> list[str]:
        errors: list[str] = []
        for key, value in pairs:
            ok, message, _note = self.save(key, value, source="import")
            if not ok:
                errors.append(f"{key}: {message}")
        return errors

    def history(self, limit: int = 10) -> list[dict[str, Any]]:
        entries = self._read_history()
        return list(reversed(entries))[: max(0, int(limit))]

    def undo_last(self) -> tuple[bool, str, str]:
        entries = self._read_history()
        if not entries:
            return False, "Nothing to undo.", ""
        last = entries.pop()
        key = str(last.get("key", ""))
        entry = get_entry(key)
        if entry is None:
            return False, "Unknown profile setting.", ""
        old = last.get("old")
        if old == entry.default:
            ok, message = reset_profile_value(self.config_manager, key)
        else:
            ok, message = set_profile_value(self.config_manager, key, old)
        if not ok:
            return False, message, ""
        self._write_history(entries)
        return True, "", self._apply(key)

    def pending_restart(self) -> list[ProfileEntry]:
        result: list[ProfileEntry] = []
        for entry in ALL_ENTRIES:
            if not entry.restart:
                continue
            if self.current(entry.key) != self._baseline.get(entry.key, entry.default):
                result.append(entry)
        return result

    def _read_history(self) -> list[dict[str, Any]]:
        if not self.history_path.exists():
            return []
        try:
            payload = json.loads(self.history_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning(f"Profile history unreadable: {exc}")
            return []
        if not isinstance(payload, list):
            return []
        return [item for item in payload if isinstance(item, dict)]

    def _write_history(self, entries: list[dict[str, Any]]) -> None:
        trimmed = entries[-HISTORY_LIMIT:]
        temporary = self.history_path.with_suffix(".tmp")
        try:
            temporary.write_text(
                json.dumps(trimmed, indent=2, sort_keys=True), encoding="utf-8"
            )
            os.replace(temporary, self.history_path)
        except OSError as exc:
            logger.warning(f"Profile history write failed: {exc}")

    def _record_history(self, key: str, old: Any, new: Any, source: str) -> None:
        if is_runtime_key(key):
            return
        if old == new:
            return
        entries = self._read_history()
        entries.append(
            {
                "at": datetime.now(UTC).isoformat(),
                "key": key,
                "old": old,
                "new": new,
                "source": source,
            }
        )
        self._write_history(entries)

    def _apply(self, key: str) -> str:
        entry = get_entry(key)
        if entry is None or entry.restart:
            return RESTART_NOTE
        if key in RISK_CONFIG_FIELDS:
            return APPLIED_NOTE if self._apply_risk() else RESTART_NOTE
        if entry.parent:
            return self._apply_cost_model()
        return APPLIED_NOTE

    def _apply_risk(self) -> bool:
        risk_manager = getattr(self.trading_service, "risk_manager", None)
        if risk_manager is None:
            return False
        from trading.risk_manager import build_risk_config

        fresh = build_risk_config(self.config_manager)
        for field in RISK_CONFIG_FIELDS:
            setattr(risk_manager.config, field, getattr(fresh, field))
        return True

    def _apply_cost_model(self) -> str:
        engine = getattr(self.trading_service, "paper_engine", None)
        if engine is None:
            return RESTART_NOTE
        from services.trading_service import build_cost_profile

        try:
            profile = build_cost_profile(self.config_manager)
        except (ValueError, TypeError) as exc:
            logger.warning(f"Cost model update refused: {exc}")
            return RESTART_NOTE
        engine.cost_profile = profile
        return APPLIED_NOTE

    def rebuild_provider_fetchers(self) -> None:
        provider = self.market_data_provider
        if provider is None:
            return
        rebuild = getattr(provider, "rebuild_keyed_fetchers", None)
        if rebuild is not None:
            rebuild()

    def drop_venue_state(self, exchange_id: str) -> None:
        exchange_service = getattr(self.trading_service, "exchange_service", None)
        drop = getattr(exchange_service, "drop_venue_state", None)
        if drop is not None:
            drop(exchange_id)
        self._reset_attestation(exchange_id)

    def _reset_attestation(self, exchange_id: str) -> None:
        attested = self.config_manager.get("exchange_attested_keys", []) or []
        if exchange_id not in [str(item) for item in attested]:
            return
        remaining = [item for item in attested if str(item) != exchange_id]
        self.config_manager.set("exchange_attested_keys", remaining)


def is_runtime_key(key: str) -> bool:
    return key in RUNTIME_PROFILE_KEYS
