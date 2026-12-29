import asyncio
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

from config.logger import logger
from domain.performance import ResolutionRecord, format_utc_timestamp, parse_utc_timestamp

_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id TEXT NOT NULL UNIQUE,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity REAL NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    price REAL NOT NULL,
    quantity REAL NOT NULL,
    fee REAL NOT NULL DEFAULT 0,
    filled_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity REAL NOT NULL,
    entry_price REAL NOT NULL,
    stale INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS equity_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equity REAL NOT NULL,
    mark_prices TEXT NOT NULL,
    captured_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS signal_resolutions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_id TEXT NOT NULL UNIQUE,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    entry REAL NOT NULL,
    stop REAL NOT NULL,
    target REAL NOT NULL,
    created_at_utc TEXT NOT NULL,
    exit_at_utc TEXT,
    exit_price REAL,
    exit_reason TEXT NOT NULL CHECK (exit_reason IN ('stop', 'target', 'expired', 'no_data')),
    candles_used INTEGER NOT NULL CHECK (candles_used >= 0),
    resolver_version TEXT NOT NULL,
    recorded_at_utc TEXT NOT NULL,
    CHECK ((exit_reason = 'no_data') = (exit_price IS NULL)),
    CHECK ((exit_reason = 'no_data') = (exit_at_utc IS NULL))
);
CREATE TRIGGER IF NOT EXISTS signal_resolutions_no_update
BEFORE UPDATE ON signal_resolutions
BEGIN
    SELECT RAISE(ABORT, 'signal_resolutions is append-only');
END;
CREATE TRIGGER IF NOT EXISTS signal_resolutions_no_delete
BEFORE DELETE ON signal_resolutions
BEGIN
    SELECT RAISE(ABORT, 'signal_resolutions is append-only');
END;
CREATE TABLE IF NOT EXISTS paper_positions_opened (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    position_id TEXT NOT NULL UNIQUE,
    signal_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    quantity REAL NOT NULL CHECK (quantity > 0),
    entry_price REAL NOT NULL CHECK (entry_price > 0),
    stop REAL NOT NULL CHECK (stop > 0),
    target REAL NOT NULL CHECK (target > 0),
    fee REAL NOT NULL DEFAULT 0,
    opened_at_utc TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS paper_positions_opened_no_update
BEFORE UPDATE ON paper_positions_opened
BEGIN
    SELECT RAISE(ABORT, 'paper_positions_opened is append-only');
END;
CREATE TRIGGER IF NOT EXISTS paper_positions_opened_no_delete
BEFORE DELETE ON paper_positions_opened
BEGIN
    SELECT RAISE(ABORT, 'paper_positions_opened is append-only');
END;
CREATE TABLE IF NOT EXISTS fill_estimates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity REAL NOT NULL,
    estimated_price REAL NOT NULL,
    estimated_slippage REAL NOT NULL,
    fill_price REAL,
    realized_slippage REAL,
    book_available INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_positions_closed (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    position_id TEXT NOT NULL UNIQUE,
    exit_price REAL NOT NULL CHECK (exit_price > 0),
    exit_reason TEXT NOT NULL CHECK (exit_reason IN ('stop', 'target', 'expired')),
    exit_at_utc TEXT NOT NULL,
    fee REAL NOT NULL DEFAULT 0,
    funding REAL NOT NULL DEFAULT 0,
    pnl REAL NOT NULL,
    closed_at_utc TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS paper_positions_closed_no_update
BEFORE UPDATE ON paper_positions_closed
BEGIN
    SELECT RAISE(ABORT, 'paper_positions_closed is append-only');
END;
CREATE TRIGGER IF NOT EXISTS paper_positions_closed_no_delete
BEFORE DELETE ON paper_positions_closed
BEGIN
    SELECT RAISE(ABORT, 'paper_positions_closed is append-only');
END;
"""

_POSITIONS_UPDATED_AT = "ALTER TABLE positions ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''"

_ENTRY_QUOTE_VOLUME = "ALTER TABLE signal_resolutions ADD COLUMN entry_quote_volume REAL"

_HMM_STATE = "ALTER TABLE signal_resolutions ADD COLUMN hmm_state TEXT"

_HMM_STATE_SOURCE = (
    "ALTER TABLE signal_resolutions ADD COLUMN hmm_state_source TEXT NOT NULL DEFAULT 'resolution'"
)

_RESOLUTION_COLUMNS = (
    "signal_id, symbol, timeframe, side, entry, stop, target, created_at_utc, "
    "exit_at_utc, exit_price, exit_reason, candles_used, resolver_version"
)


DEFAULT_PATH = "runs/paper_ledger.db"


class PaperLedger:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or DEFAULT_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._schema_ready = False
        self._schema_lock = asyncio.Lock()

    async def _connect(self) -> aiosqlite.Connection:
        connection = await aiosqlite.connect(self.path, timeout=30.0)
        await connection.execute("PRAGMA journal_mode=WAL")
        await connection.execute("PRAGMA busy_timeout=30000")
        await self._ensure_schema(connection)
        return connection

    async def _ensure_schema(self, connection: aiosqlite.Connection) -> None:
        async with self._schema_lock:
            if self._schema_ready:
                return
            await connection.executescript(_SCHEMA)
            try:
                await connection.execute(_POSITIONS_UPDATED_AT)
            except aiosqlite.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
            await self._ensure_entry_quote_volume(connection)
            await self._ensure_hmm_state(connection)
            await self._ensure_hmm_state_source(connection)
            await connection.commit()
            self._schema_ready = True

    async def _ensure_entry_quote_volume(self, connection: aiosqlite.Connection) -> None:
        cursor = await connection.execute("PRAGMA table_info(signal_resolutions)")
        columns = {str(row[1]) for row in await cursor.fetchall()}
        if "entry_quote_volume" in columns:
            return
        await connection.execute(_ENTRY_QUOTE_VOLUME)

    async def _ensure_hmm_state(self, connection: aiosqlite.Connection) -> None:
        cursor = await connection.execute("PRAGMA table_info(signal_resolutions)")
        columns = {str(row[1]) for row in await cursor.fetchall()}
        if "hmm_state" in columns:
            return
        await connection.execute(_HMM_STATE)

    async def _ensure_hmm_state_source(self, connection: aiosqlite.Connection) -> None:
        cursor = await connection.execute("PRAGMA table_info(signal_resolutions)")
        columns = {str(row[1]) for row in await cursor.fetchall()}
        if "hmm_state_source" in columns:
            return
        await connection.execute(_HMM_STATE_SOURCE)

    async def initialize(self) -> None:
        connection = await self._connect()
        await connection.close()

    async def append_order(
        self, signal_id: str, symbol: str, side: str, quantity: float
    ) -> int | None:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "INSERT INTO orders(signal_id, symbol, side, quantity, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (signal_id, symbol, side, float(quantity), datetime.now(UTC).isoformat()),
            )
            await connection.commit()
            return int(cursor.lastrowid)
        except aiosqlite.IntegrityError:
            return None
        finally:
            await connection.close()

    async def snapshot_equity(
        self, cash: float, positions: Iterable[dict[str, Any]], marks: dict[str, float]
    ) -> float:
        equity = float(cash)
        connection = await self._connect()
        try:
            for position in positions:
                quantity = float(position["quantity"])
                entry_price = float(position["entry_price"])
                price = marks.get(position["symbol"])
                if price is None:
                    await self._mark_position_stale(position, connection)
                    logger.warning(
                        f"Missing mark price for paper position {position['symbol']}; "
                        "equity values the stale position at its entry price."
                    )
                    equity += quantity * entry_price
                    continue
                await self._mark_position_fresh(position, connection)
                if position.get("side", "buy").lower() in {"buy", "long"}:
                    equity += quantity * float(price)
                else:
                    equity += quantity * (2.0 * entry_price - float(price))
            await connection.execute(
                "INSERT INTO equity_snapshots(equity, mark_prices, captured_at) VALUES (?, ?, ?)",
                (equity, json.dumps(marks, sort_keys=True), datetime.now(UTC).isoformat()),
            )
            await connection.commit()
        finally:
            await connection.close()
        return equity

    async def load_equity_snapshots(self) -> list[float]:
        connection = await self._connect()
        try:
            cursor = await connection.execute("SELECT equity FROM equity_snapshots ORDER BY id")
            rows = await cursor.fetchall()
        finally:
            await connection.close()
        return [float(row[0]) for row in rows]

    async def record_resolution(
        self,
        resolution: ResolutionRecord,
        hmm_state: str | None = None,
        hmm_state_source: str = "legacy",
    ) -> bool:
        connection = await self._connect()
        try:
            await connection.execute(
                "INSERT INTO signal_resolutions(signal_id, symbol, timeframe, side, entry, stop, "
                "target, created_at_utc, exit_at_utc, exit_price, exit_reason, candles_used, "
                "resolver_version, recorded_at_utc, entry_quote_volume, hmm_state, "
                "hmm_state_source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    resolution.signal_id,
                    resolution.symbol,
                    resolution.timeframe,
                    resolution.side,
                    float(resolution.entry),
                    float(resolution.stop),
                    float(resolution.target),
                    format_utc_timestamp(resolution.created_at),
                    None
                    if resolution.exit_at is None
                    else format_utc_timestamp(resolution.exit_at),
                    None if resolution.exit_price is None else float(resolution.exit_price),
                    resolution.exit_reason,
                    int(resolution.candles_used),
                    resolution.resolver_version,
                    format_utc_timestamp(datetime.now(UTC)),
                    None
                    if getattr(resolution, "entry_quote_volume", None) is None
                    else float(resolution.entry_quote_volume),
                    None if not hmm_state else str(hmm_state),
                    str(hmm_state_source),
                ),
            )
            await connection.commit()
            return True
        except aiosqlite.IntegrityError as exc:
            message = str(exc)
            if "UNIQUE constraint failed" not in message or "signal_id" not in message:
                raise
            logger.debug(f"Duplicate resolution ignored for {resolution.signal_id}")
            return False
        finally:
            await connection.close()

    async def load_labeled_resolutions(self) -> list[dict[str, Any]]:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "SELECT signal_id, symbol, timeframe, side, created_at_utc, exit_reason, "
                "entry, stop, target, hmm_state, hmm_state_source FROM signal_resolutions "
                "WHERE exit_reason IN ('target', 'stop') "
                "ORDER BY created_at_utc, signal_id"
            )
            rows = await cursor.fetchall()
        finally:
            await connection.close()
        return [
            {
                "signal_id": str(row[0]),
                "symbol": str(row[1]),
                "timeframe": str(row[2]),
                "side": str(row[3]),
                "created_at_utc": str(row[4]),
                "exit_reason": str(row[5]),
                "entry": float(row[6]),
                "stop": float(row[7]),
                "target": float(row[8]),
                "hmm_state": None if row[9] is None else str(row[9]),
                "hmm_state_source": "resolution" if row[10] is None else str(row[10]),
            }
            for row in rows
        ]

    async def has_resolution(self, signal_id: str) -> bool:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "SELECT 1 FROM signal_resolutions WHERE signal_id = ? LIMIT 1",
                (signal_id,),
            )
            row = await cursor.fetchone()
            return row is not None
        finally:
            await connection.close()

    async def has_order(self, signal_id: str) -> bool:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "SELECT 1 FROM orders WHERE signal_id = ? LIMIT 1",
                (signal_id,),
            )
            row = await cursor.fetchone()
            return row is not None
        finally:
            await connection.close()

    async def append_position_opened(
        self,
        position_id: str,
        signal_id: str,
        symbol: str,
        timeframe: str,
        side: str,
        quantity: float,
        entry_price: float,
        stop: float,
        target: float,
        fee: float,
        opened_at_utc: datetime,
    ) -> bool:
        connection = await self._connect()
        try:
            await connection.execute(
                "INSERT INTO paper_positions_opened(position_id, signal_id, symbol, timeframe, "
                "side, quantity, entry_price, stop, target, fee, opened_at_utc) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    position_id,
                    signal_id,
                    symbol,
                    timeframe,
                    side,
                    float(quantity),
                    float(entry_price),
                    float(stop),
                    float(target),
                    float(fee),
                    format_utc_timestamp(opened_at_utc),
                ),
            )
            await connection.commit()
            return True
        except aiosqlite.IntegrityError:
            logger.debug(f"Duplicate paper position {position_id} ignored")
            return False
        finally:
            await connection.close()

    async def append_position_closed(
        self,
        position_id: str,
        exit_price: float,
        exit_reason: str,
        exit_at_utc: datetime,
        fee: float,
        funding: float,
        pnl: float,
        closed_at_utc: datetime,
    ) -> bool:
        connection = await self._connect()
        try:
            await connection.execute(
                "INSERT INTO paper_positions_closed(position_id, exit_price, exit_reason, "
                "exit_at_utc, fee, funding, pnl, closed_at_utc) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    position_id,
                    float(exit_price),
                    exit_reason,
                    format_utc_timestamp(exit_at_utc),
                    float(fee),
                    float(funding),
                    float(pnl),
                    format_utc_timestamp(closed_at_utc),
                ),
            )
            await connection.commit()
            return True
        except aiosqlite.IntegrityError:
            logger.debug(f"Duplicate paper close {position_id} ignored")
            return False
        finally:
            await connection.close()

    async def load_open_positions(self) -> list[dict[str, Any]]:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "SELECT position_id, signal_id, symbol, timeframe, side, quantity, entry_price, "
                "stop, target, fee, opened_at_utc FROM paper_positions_opened "
                "WHERE position_id NOT IN (SELECT position_id FROM paper_positions_closed) "
                "ORDER BY opened_at_utc, position_id"
            )
            rows = await cursor.fetchall()
        finally:
            await connection.close()
        return [
            {
                "position_id": str(row[0]),
                "signal_id": str(row[1]),
                "symbol": str(row[2]),
                "timeframe": str(row[3]),
                "side": str(row[4]),
                "quantity": float(row[5]),
                "entry_price": float(row[6]),
                "stop": float(row[7]),
                "target": float(row[8]),
                "fee": float(row[9]),
                "opened_at_utc": parse_utc_timestamp(str(row[10])),
            }
            for row in rows
        ]

    async def load_closed_positions(self) -> list[dict[str, Any]]:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "SELECT closed.position_id, closed.exit_price, closed.exit_reason, "
                "closed.exit_at_utc, closed.fee, closed.funding, closed.pnl, "
                "opened.entry_price, opened.quantity, opened.fee FROM paper_positions_closed "
                "AS closed JOIN paper_positions_opened AS opened "
                "ON opened.position_id = closed.position_id "
                "ORDER BY closed.exit_at_utc, closed.position_id"
            )
            rows = await cursor.fetchall()
        finally:
            await connection.close()
        result: list[dict[str, Any]] = []
        for row in rows:
            pnl = float(row[6])
            notional = float(row[7]) * float(row[8])
            fraction = pnl / notional if notional > 0.0 else 0.0
            result.append(
                {
                    "position_id": str(row[0]),
                    "exit_price": float(row[1]),
                    "exit_reason": str(row[2]),
                    "exit_at_utc": parse_utc_timestamp(str(row[3])),
                    "fee": float(row[4]),
                    "funding": float(row[5]),
                    "pnl": pnl,
                    "entry_fee": float(row[9]),
                    "return_fraction": fraction,
                }
            )
        return result

    async def record_fill_estimate(
        self,
        order_id: str,
        symbol: str,
        side: str,
        quantity: float,
        estimated_price: float,
        estimated_slippage: float,
        book_available: int = 0,
    ) -> bool:
        connection = await self._connect()
        try:
            await connection.execute(
                "INSERT INTO fill_estimates(order_id, symbol, side, quantity, estimated_price, "
                "estimated_slippage, fill_price, realized_slippage, book_available, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(order_id),
                    str(symbol),
                    str(side),
                    float(quantity),
                    float(estimated_price),
                    float(estimated_slippage),
                    None,
                    None,
                    int(book_available),
                    datetime.now(UTC).isoformat(),
                ),
            )
            await connection.commit()
            return True
        except aiosqlite.Error as exc:
            logger.debug(f"Fill estimate write failed for {order_id}: {exc}")
            return False
        finally:
            await connection.close()

    async def settle_fill_estimate(
        self, order_id: str, fill_price: float, realized_slippage: float
    ) -> bool:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "UPDATE fill_estimates SET fill_price = ?, realized_slippage = ? "
                "WHERE order_id = ? AND fill_price IS NULL",
                (float(fill_price), float(realized_slippage), str(order_id)),
            )
            await connection.commit()
            return int(cursor.rowcount or 0) > 0
        except aiosqlite.Error as exc:
            logger.debug(f"Fill estimate settle failed for {order_id}: {exc}")
            return False
        finally:
            await connection.close()

    async def load_fill_estimates(self, limit: int = 200) -> list[dict[str, Any]]:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "SELECT order_id, symbol, side, quantity, estimated_price, estimated_slippage, "
                "fill_price, realized_slippage, book_available, created_at "
                "FROM fill_estimates ORDER BY created_at DESC, id DESC LIMIT ?",
                (int(limit),),
            )
            rows = await cursor.fetchall()
        finally:
            await connection.close()
        return [
            {
                "order_id": str(row[0]),
                "symbol": str(row[1]),
                "side": str(row[2]),
                "quantity": float(row[3]),
                "estimated_price": float(row[4]),
                "estimated_slippage": float(row[5]),
                "fill_price": None if row[6] is None else float(row[6]),
                "realized_slippage": None if row[7] is None else float(row[7]),
                "book_available": int(row[8]),
                "created_at": str(row[9]),
            }
            for row in rows
        ]

    async def load_resolutions(
        self, start_utc: datetime, end_utc: datetime
    ) -> list[ResolutionRecord]:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                f"SELECT {_RESOLUTION_COLUMNS}, entry_quote_volume FROM signal_resolutions "
                "WHERE COALESCE(exit_at_utc, created_at_utc) BETWEEN ? AND ? "
                "ORDER BY (exit_at_utc IS NULL), exit_at_utc, signal_id",
                (format_utc_timestamp(start_utc), format_utc_timestamp(end_utc)),
            )
            rows = await cursor.fetchall()
        finally:
            await connection.close()
        records = [_resolution_from_row(row) for row in rows]
        records.sort(key=_resolution_sort_key)
        return records

    async def _mark_position_stale(
        self, position: dict[str, Any], connection: aiosqlite.Connection
    ) -> None:
        if position.get("id") is not None:
            await connection.execute(
                "UPDATE positions SET stale = 1, updated_at = ? WHERE id = ?",
                (datetime.now(UTC).isoformat(), int(position["id"])),
            )

    async def _mark_position_fresh(
        self, position: dict[str, Any], connection: aiosqlite.Connection
    ) -> None:
        if position.get("id") is not None:
            await connection.execute(
                "UPDATE positions SET stale = 0, updated_at = ? WHERE id = ?",
                (datetime.now(UTC).isoformat(), int(position["id"])),
            )

    async def close(self) -> None:
        return None


def _resolution_sort_key(record: ResolutionRecord) -> tuple[int, str, str]:
    if record.exit_at is None:
        return (1, "", record.signal_id)
    return (0, format_utc_timestamp(record.exit_at), record.signal_id)


def _resolution_from_row(row: tuple[Any, ...]) -> ResolutionRecord:
    exit_at = row[8]
    return ResolutionRecord(
        signal_id=str(row[0]),
        symbol=str(row[1]),
        timeframe=str(row[2]),
        side=str(row[3]),
        entry=float(row[4]),
        stop=float(row[5]),
        target=float(row[6]),
        created_at=parse_utc_timestamp(str(row[7])),
        exit_at=None if exit_at is None else parse_utc_timestamp(str(exit_at)),
        exit_price=None if row[9] is None else float(row[9]),
        exit_reason=str(row[10]),
        candles_used=int(row[11]),
        resolver_version=str(row[12]),
        entry_quote_volume=None if row[13] is None else float(row[13]),
    )
