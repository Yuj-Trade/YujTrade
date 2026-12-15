import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aiosqlite

from config.logger import logger

SCHEMA = """
CREATE TABLE IF NOT EXISTS orderbook_snapshots (
    symbol TEXT NOT NULL,
    ts TEXT NOT NULL,
    bids_json TEXT NOT NULL,
    asks_json TEXT NOT NULL,
    PRIMARY KEY (symbol, ts)
);
"""


DEFAULT_PATH = "runs/orderbook.db"


class OrderbookRecorder:
    def __init__(
        self,
        provider: Any,
        config_manager: Any,
        path: str | Path | None = None,
    ) -> None:
        self.provider = provider
        self.path = Path(path or DEFAULT_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.symbols = [str(symbol) for symbol in (config_manager.get("symbols") or [])]
        self.interval = int(config_manager.get("orderbook_snapshot_interval_seconds", 300))
        self.levels = int(config_manager.get("orderbook_depth_levels", 20))
        self.retention_days = int(config_manager.get("orderbook_retention_days", 14))
        self._closed = False

    async def initialize(self) -> None:
        connection = await aiosqlite.connect(self.path)
        try:
            await connection.executescript(SCHEMA)
            await connection.commit()
        finally:
            await connection.close()

    async def snapshot_once(self) -> int:
        await self.initialize()
        moment = datetime.now(UTC).isoformat()
        written = 0
        for symbol in self.symbols:
            try:
                book = self.provider.get_order_book(symbol)
                if asyncio.iscoroutine(book):
                    book = await book
            except Exception as exc:
                logger.warning(f"Order book snapshot failed for {symbol}: {exc}")
                continue
            if book is None:
                continue
            bids = list(getattr(book, "bids", []) or [])[: self.levels]
            asks = list(getattr(book, "asks", []) or [])[: self.levels]
            if not bids and not asks:
                continue
            try:
                connection = await aiosqlite.connect(self.path)
                try:
                    await connection.execute(
                        "INSERT OR REPLACE INTO orderbook_snapshots(symbol, ts, bids_json, "
                        "asks_json) VALUES (?, ?, ?, ?)",
                        (
                            symbol,
                            moment,
                            json.dumps([[float(price), float(size)] for price, size in bids]),
                            json.dumps([[float(price), float(size)] for price, size in asks]),
                        ),
                    )
                    await connection.commit()
                    written += 1
                finally:
                    await connection.close()
            except Exception as exc:
                logger.warning(f"Order book snapshot store failed for {symbol}: {exc}")
        await self.prune(moment)
        return written

    async def prune(self, now: str | None = None) -> int:
        if self.retention_days <= 0:
            return 0
        moment = now or datetime.now(UTC).isoformat()
        cutoff = (datetime.now(UTC) - timedelta(days=self.retention_days)).isoformat()
        try:
            connection = await aiosqlite.connect(self.path)
            try:
                cursor = await connection.execute(
                    "DELETE FROM orderbook_snapshots WHERE ts < ?", (cutoff,)
                )
                await connection.commit()
                removed = int(cursor.rowcount or 0)
            finally:
                await connection.close()
        except Exception as exc:
            logger.warning(f"Order book retention prune failed: {exc}")
            return 0
        del moment
        return removed

    async def latest(self, symbol: str) -> dict[str, Any] | None:
        try:
            connection = await aiosqlite.connect(self.path)
            try:
                cursor = await connection.execute(
                    "SELECT ts, bids_json, asks_json FROM orderbook_snapshots "
                    "WHERE symbol = ? ORDER BY ts DESC LIMIT 1",
                    (symbol,),
                )
                row = await cursor.fetchone()
            finally:
                await connection.close()
        except Exception as exc:
            logger.debug(f"Order book read failed for {symbol}: {exc}")
            return None
        if row is None:
            return None
        try:
            bids = [(float(price), float(size)) for price, size in json.loads(str(row[1]))]
            asks = [(float(price), float(size)) for price, size in json.loads(str(row[2]))]
        except (TypeError, ValueError):
            return None
        return {"ts": str(row[0]), "bids": bids, "asks": asks}

    async def run_forever(self) -> None:
        await self.initialize()
        logger.info(
            f"Order book recorder started for {len(self.symbols)} symbol(s) every "
            f"{self.interval} second(s)."
        )
        while not self._closed:
            try:
                written = await self.snapshot_once()
                logger.debug(f"Order book recorder stored {written} snapshot(s).")
            except Exception as exc:
                logger.warning(f"Order book recorder cycle failed: {exc}")
            await asyncio.sleep(max(1, self.interval))

    def close(self) -> None:
        self._closed = True
