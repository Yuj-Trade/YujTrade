from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

MUTE_KEY = "notifications_muted_until"


def _aware(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment


def _parse_moment(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return _aware(value)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return _aware(parsed)


def is_muted(now_utc: datetime, muted_until: str) -> bool:
    until = _parse_moment(muted_until)
    if until is None:
        return False
    return _aware(now_utc) < until


def in_quiet_hours(
    now_utc: datetime,
    enabled: bool,
    start: int,
    end: int,
    timezone: str,
) -> bool:
    if not enabled:
        return False
    if int(start) == int(end):
        return False
    zone = UTC
    name = str(timezone or "UTC").strip()
    if name:
        try:
            zone = ZoneInfo(name)
        except Exception:
            zone = UTC
    hour = _aware(now_utc).astimezone(zone).hour
    if int(start) < int(end):
        return int(start) <= hour < int(end)
    return hour >= int(start) or hour < int(end)


def automatic_signals_allowed(now_utc: datetime, config: Any) -> bool:
    if is_muted(now_utc, str(config.get(MUTE_KEY, "") or "")):
        return False
    enabled = bool(config.get("quiet_hours_enabled", False))
    start = int(config.get("quiet_hours_start", 23) or 0)
    end = int(config.get("quiet_hours_end", 7) or 0)
    timezone = str(config.get("quiet_hours_timezone", "UTC") or "UTC")
    return not in_quiet_hours(now_utc, enabled, start, end, timezone)


def outcome_notifications_allowed(now_utc: datetime, config: Any) -> bool:
    return not is_muted(now_utc, str(config.get(MUTE_KEY, "") or ""))
