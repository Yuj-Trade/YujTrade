import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS trials (
    study TEXT NOT NULL,
    trial_id TEXT NOT NULL,
    params_json TEXT NOT NULL,
    sharpe REAL NOT NULL,
    n_obs INTEGER NOT NULL,
    returns_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (study, trial_id)
);
"""


class TrialRegistry:
    def __init__(self, path: str | Path = "runs/trial_registry.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    async def initialize(self) -> None:
        connection = await self._connect()
        await connection.close()

    async def _connect(self) -> aiosqlite.Connection:
        connection = await aiosqlite.connect(self.path)
        await connection.executescript(SCHEMA)
        await connection.commit()
        return connection

    async def record(
        self,
        study: str,
        trial_id: str,
        params: dict[str, Any],
        sharpe: float,
        n_obs: int,
        returns: list[float],
    ) -> bool:
        connection = await self._connect()
        try:
            await connection.execute(
                "INSERT OR REPLACE INTO trials(study, trial_id, params_json, sharpe, n_obs, "
                "returns_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(study),
                    str(trial_id),
                    json.dumps(params, sort_keys=True, default=str),
                    float(sharpe),
                    int(n_obs),
                    json.dumps([float(value) for value in returns]),
                    datetime.now(UTC).isoformat(),
                ),
            )
            await connection.commit()
            return True
        except aiosqlite.Error as exc:
            from config.logger import logger

            logger.warning(f"Trial registry write failed for {study}/{trial_id}: {exc}")
            return False
        finally:
            await connection.close()

    async def trials(self, study: str) -> list[dict[str, Any]]:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "SELECT trial_id, params_json, sharpe, n_obs, returns_json, created_at "
                "FROM trials WHERE study = ? ORDER BY created_at, trial_id",
                (str(study),),
            )
            rows = await cursor.fetchall()
        finally:
            await connection.close()
        result: list[dict[str, Any]] = []
        for row in rows:
            try:
                params = json.loads(str(row[1]))
                returns = json.loads(str(row[4]))
            except (TypeError, ValueError):
                continue
            result.append(
                {
                    "trial_id": str(row[0]),
                    "params": params if isinstance(params, dict) else {},
                    "sharpe": float(row[2]),
                    "n_obs": int(row[3]),
                    "returns": [float(value) for value in returns]
                    if isinstance(returns, list)
                    else [],
                    "created_at": str(row[5]),
                }
            )
        return result

    async def count(self, study: str) -> int:
        connection = await self._connect()
        try:
            cursor = await connection.execute(
                "SELECT COUNT(*) FROM trials WHERE study = ?", (str(study),)
            )
            row = await cursor.fetchone()
        finally:
            await connection.close()
        return int(row[0]) if row else 0

    async def close(self) -> None:
        return None
