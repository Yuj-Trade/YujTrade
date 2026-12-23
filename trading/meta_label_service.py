import json
import math
from collections import OrderedDict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

from common.artifact_cache import ArtifactCache, artifact_fingerprint
from common.constants import TIME_FRAMES
from config.logger import logger
from domain.meta_label import CONFIDENCE_FEATURE, DIRECTION_FEATURE, TIMEFRAME_FEATURE
from modeling.artifacts import ArtifactRegistry
from modeling.meta_model import META_MODEL_TYPE, MetaLabelFit, MetaLabelModel, load_model

MODES = ("off", "shadow", "enforce")
VECTOR_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%f+00:00"
MAX_CACHED_PROBABILITIES = 5000


def _timeframe_code(timeframe: str) -> float:
    frames = list(TIME_FRAMES)
    if timeframe in frames:
        return float(frames.index(timeframe))
    return float(len(frames))


def _side_code(signal: Any) -> float:
    value = getattr(signal.signal_type, "value", signal.signal_type)
    return 1.0 if str(value) == "buy" else -1.0


class MetaLabelService:
    def __init__(self, config_manager: Any, feature_store_path: str | Path | None = None) -> None:
        mode = str(config_manager.get("meta_label_mode", "off")).strip().lower()
        if mode not in MODES:
            raise ValueError(f"meta_label_mode must be one of {MODES}")
        self.mode = mode
        self.threshold = float(config_manager.get("meta_label_threshold", 0.55))
        self.min_samples = int(config_manager.get("meta_label_min_samples", 300))
        self.feature_store_path = Path(
            feature_store_path
            if feature_store_path is not None
            else str(config_manager.get("feature_store_path", "runs/feature_store.db"))
        )
        self.registry = ArtifactRegistry()
        self._artifact_cache = ArtifactCache(
            refresh_seconds=float(config_manager.get("artifact_refresh_seconds", 300))
        )
        self._fits: dict[tuple[str, str], MetaLabelFit] = {}
        self._cache: OrderedDict[str, float] = OrderedDict()

    def model_for(self, symbol: str, timeframe: str) -> MetaLabelModel | None:
        key = (symbol, timeframe)
        directory = self.registry.current_dir(META_MODEL_TYPE, symbol, timeframe)
        fingerprint = artifact_fingerprint(directory, "")

        def loader():
            current = self.registry.current_dir(META_MODEL_TYPE, symbol, timeframe)
            if current is None:
                return None
            try:
                model = load_model(current)
            except Exception as exc:
                logger.warning(f"Meta-label artifact unreadable for {symbol}-{timeframe}: {exc}")
                return None
            self._fits[key] = model.fit
            return model

        return self._artifact_cache.get(key, loader, fingerprint)

    def has_model(self, symbol: str, timeframe: str) -> bool:
        return self.model_for(symbol, timeframe) is not None

    def cached_fits(self) -> list[MetaLabelFit]:
        return list(self._fits.values())

    def cached_probability(self, symbol: str, timeframe: str, candle_time: Any) -> float | None:
        moment = candle_time
        if hasattr(moment, "isoformat"):
            moment = moment.isoformat()
        return self._cache.get(f"{symbol}|{timeframe}|{moment}")

    def probability(self, signal: Any) -> float | None:
        if self.model_for(signal.symbol, signal.timeframe) is None:
            return None
        return self.cached_probability(signal.symbol, signal.timeframe, signal.timestamp)

    async def _stored_vector(
        self, symbol: str, timeframe: str, candle_time: Any, store_hash: str = ""
    ) -> dict[str, float] | None:
        moment = candle_time
        if hasattr(moment, "to_pydatetime"):
            moment = moment.to_pydatetime()
        if not isinstance(moment, datetime):
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        stamp = moment.astimezone(UTC).strftime(VECTOR_TIMESTAMP_FORMAT)
        if not self.feature_store_path.exists():
            return None
        try:
            connection = await aiosqlite.connect(self.feature_store_path)
            try:
                cursor = await connection.execute(
                    "SELECT feature_list_json, values_json FROM feature_vectors "
                    "WHERE symbol = ? AND timeframe = ? AND candle_time_utc = ? "
                    "AND feature_set_hash = ?",
                    (symbol, timeframe, stamp, store_hash),
                )
                row = await cursor.fetchone()
            finally:
                await connection.close()
        except Exception as exc:
            logger.debug(f"Meta-label feature read failed for {symbol}-{timeframe}: {exc}")
            return None
        if row is None:
            return None
        try:
            feature_list = json.loads(str(row[0]))
            values = json.loads(str(row[1]))
        except (TypeError, ValueError) as exc:
            logger.debug(f"Meta-label feature row unreadable for {symbol}-{timeframe}: {exc}")
            return None
        if not isinstance(feature_list, list) or not isinstance(values, dict):
            return None
        vector: dict[str, float] = {}
        for name in feature_list:
            value = values.get(str(name))
            if value is None:
                return None
            number = float(value)
            if not math.isfinite(number):
                return None
            vector[str(name)] = number
        return vector

    async def probability_for(self, signal: Any) -> float | None:
        if self.mode == "off":
            return None
        model = self.model_for(signal.symbol, signal.timeframe)
        if model is None:
            return None
        vector = await self._stored_vector(
            signal.symbol,
            signal.timeframe,
            signal.timestamp,
            str(getattr(model.fit, "store_feature_set_hash", "")),
        )
        if vector is None:
            return None
        values: dict[str, float] = dict(vector)
        values[CONFIDENCE_FEATURE] = float(signal.confidence_score)
        values[DIRECTION_FEATURE] = _side_code(signal)
        values[TIMEFRAME_FEATURE] = _timeframe_code(signal.timeframe)
        try:
            probability = model.probability(model.feature_list, values)
        except Exception as exc:
            logger.debug(f"Meta-label scoring failed for {signal.symbol}: {exc}")
            return None
        if not math.isfinite(probability):
            return None
        self._cache[self._stamp(signal.symbol, signal.timeframe, signal.timestamp)] = probability
        while len(self._cache) > MAX_CACHED_PROBABILITIES:
            self._cache.popitem(last=False)
        return probability

    def _stamp(self, symbol: str, timeframe: str, candle_time: Any) -> str:
        moment = candle_time
        if hasattr(moment, "isoformat"):
            moment = moment.isoformat()
        return f"{symbol}|{timeframe}|{moment}"

    async def prime(self, signals: list[Any]) -> None:
        if self.mode == "off":
            return
        for signal in signals:
            try:
                await self.probability_for(signal)
            except Exception as exc:
                logger.debug(f"Meta-label priming failed for {signal.symbol}: {exc}")
