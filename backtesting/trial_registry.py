import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

from domain.telegram_read_models import StudyStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS trials (
    study TEXT NOT NULL,
    trial_id TEXT NOT NULL,
    params_json TEXT NOT NULL,
    sharpe REAL NOT NULL,
    n_obs INTEGER NOT NULL,
    returns_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    objective REAL,
    series_kind TEXT NOT NULL DEFAULT 'legacy',
    PRIMARY KEY (study, trial_id)
);
"""

SERIES_KINDS = {"legacy", "walk_forward_oos", "cpcv_median_path", "unavailable"}


DEFAULT_PATH = "runs/trial_registry.db"


class TrialRegistry:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path or DEFAULT_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    async def initialize(self) -> None:
        connection = await self._connect()
        await connection.close()

    async def _connect(self) -> aiosqlite.Connection:
        connection = await aiosqlite.connect(self.path)
        await connection.executescript(SCHEMA)
        cursor = await connection.execute("PRAGMA table_info(trials)")
        columns = {str(row[1]) for row in await cursor.fetchall()}
        if "objective" not in columns:
            await connection.execute("ALTER TABLE trials ADD COLUMN objective REAL")
        if "series_kind" not in columns:
            await connection.execute(
                "ALTER TABLE trials ADD COLUMN series_kind TEXT NOT NULL DEFAULT 'legacy'"
            )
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
        objective: float | None = None,
        series_kind: str = "legacy",
    ) -> bool:
        if series_kind not in SERIES_KINDS:
            raise ValueError(f"unknown series_kind {series_kind!r}")
        connection = await self._connect()
        try:
            await connection.execute(
                "INSERT OR REPLACE INTO trials(study, trial_id, params_json, sharpe, n_obs, "
                "returns_json, created_at, objective, series_kind) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(study),
                    str(trial_id),
                    json.dumps(params, sort_keys=True, default=str),
                    float(sharpe),
                    int(n_obs),
                    json.dumps([float(value) for value in returns]),
                    datetime.now(UTC).isoformat(),
                    None if objective is None else float(objective),
                    str(series_kind),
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
                "SELECT trial_id, params_json, sharpe, n_obs, returns_json, created_at, "
                "objective, series_kind FROM trials WHERE study = ? ORDER BY created_at, trial_id",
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
                    "objective": None if row[6] is None else float(row[6]),
                    "series_kind": str(row[7]) if row[7] is not None else "legacy",
                }
            )
        return result

    async def latest_study_summary(self) -> StudyStatus | None:
        if not self.path.exists():
            return None
        connection = await aiosqlite.connect(self.path)
        try:
            cursor = await connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'trials'"
            )
            if await cursor.fetchone() is None:
                return None
            cursor = await connection.execute(
                "SELECT study, COUNT(*), MAX(sharpe) FROM trials "
                "GROUP BY study ORDER BY MAX(created_at) DESC LIMIT 1"
            )
            row = await cursor.fetchone()
        except aiosqlite.Error as exc:
            from config.logger import logger

            logger.warning(f"Latest trial study summary query failed: {exc}")
            return None
        finally:
            await connection.close()
        if row is None:
            return None
        return StudyStatus(
            study_id=str(row[0]),
            trials=int(row[1]),
            best_value=None if row[2] is None else float(row[2]),
            deflated_sharpe=None,
            pbo=None,
        )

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
