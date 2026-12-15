from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aiosqlite

from config.logger import logger
from domain.event_schema import MarketEvent, is_veto_event
from domain.telegram_read_models import EventRow

MODES = ("off", "shadow", "enforce")
DEFAULT_TYPES = ("hack", "exploit", "delisting", "regulatory_ban")


DEFAULT_PATH = "runs/llm_events.db"


class EventVetoService:
    def __init__(
        self,
        config: Any,
        symbols: list[str] | None = None,
        path: str | Path | None = None,
    ) -> None:
        mode = str(config.get("event_veto_mode", "off")).strip().lower()
        if mode not in MODES:
            raise ValueError(f"event_veto_mode must be one of {MODES}")
        self.mode = mode
        self.severity_min = int(config.get("event_veto_severity_min", 4))
        self.hours = float(config.get("event_veto_hours", 24))
        raw = str(config.get("event_veto_types", ",".join(DEFAULT_TYPES)))
        self.types = tuple(item.strip() for item in raw.split(",") if item.strip())
        self.path = Path(path or DEFAULT_PATH)
        self.symbols = list(symbols) if symbols is not None else None
        self._blocked: dict[str, str] = {}

    def remember(self, blocked: dict[str, str]) -> None:
        self._blocked = dict(blocked)

    def snapshot(self) -> dict[str, str]:
        return dict(self._blocked)

    async def recent_events(self, limit: int, severity: int | None = None) -> list[EventRow]:
        if not self.path.exists():
            return []
        try:
            connection = await aiosqlite.connect(self.path)
            try:
                cursor = await connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'market_events'"
                )
                if await cursor.fetchone() is None:
                    return []
                if severity is None:
                    cursor = await connection.execute(
                        "SELECT asset, event_type, direction, severity, published_at "
                        "FROM market_events ORDER BY published_at DESC LIMIT ?",
                        (int(limit),),
                    )
                else:
                    cursor = await connection.execute(
                        "SELECT asset, event_type, direction, severity, published_at "
                        "FROM market_events WHERE severity >= ? "
                        "ORDER BY published_at DESC LIMIT ?",
                        (int(severity), int(limit)),
                    )
                rows = await cursor.fetchall()
            finally:
                await connection.close()
        except Exception as exc:
            logger.warning(f"Event feed read failed: {exc}")
            return []
        events: list[EventRow] = []
        for asset, event_type, direction, severity_value, published in rows:
            try:
                published_at = datetime.fromisoformat(str(published))
            except ValueError:
                published_at = None
            if published_at is not None and published_at.tzinfo is None:
                published_at = published_at.replace(tzinfo=UTC)
            events.append(
                EventRow(
                    severity=int(severity_value),
                    symbol=str(asset),
                    event_type=str(event_type),
                    direction=str(direction),
                    published_at=published_at,
                )
            )
        return events

    def base_assets(self) -> list[str]:
        from common.constants import SYMBOLS

        universe = list(self.symbols) if self.symbols is not None else list(SYMBOLS)
        result: list[str] = []
        for symbol in universe:
            base = str(symbol).split("/")[0].upper()
            if base and base not in result:
                result.append(base)
        return result

    async def blocked_assets(self, now: datetime | None = None) -> dict[str, str]:
        if self.mode == "off":
            return {}
        moment = now or datetime.now(UTC)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        cutoff = (moment - timedelta(hours=self.hours)).isoformat()
        if not self.path.exists():
            return {}
        try:
            connection = await aiosqlite.connect(self.path)
            try:
                cursor = await connection.execute(
                    "SELECT asset, event_type, severity, confidence, published_at, "
                    "content_hash, source_id, model, prompt_version FROM market_events "
                    "WHERE julianday(published_at) >= julianday(?)",
                    (cutoff,),
                )
                rows = await cursor.fetchall()
            finally:
                await connection.close()
        except Exception as exc:
            logger.warning(f"Event veto read failed: {exc}")
            if self.mode == "enforce":
                raise RuntimeError("event veto read failed") from exc
            return {}
        blocked: dict[str, str] = {}
        for row in rows:
            try:
                event = MarketEvent(
                    asset=str(row[0]),
                    event_type=str(row[1]),
                    direction="neutral",
                    severity=int(row[2]),
                    confidence=float(row[3]),
                    source_id=str(row[6]),
                    published_at=datetime.fromisoformat(str(row[4])),
                    content_hash=str(row[5]),
                    model=str(row[7]),
                    prompt_version=str(row[8]),
                )
            except (TypeError, ValueError):
                continue
            if is_veto_event(event, self.severity_min, self.types):
                blocked[event.asset] = event.event_type
        return blocked

    async def blocked_symbols(self, now: datetime | None = None) -> dict[str, str]:
        blocked = await self.blocked_assets(now)
        if not blocked:
            return {}
        result: dict[str, str] = {}
        for symbol in self.symbols if self.symbols is not None else []:
            base = str(symbol).split("/")[0].upper()
            if base in blocked:
                result[str(symbol)] = blocked[base]
        return result
