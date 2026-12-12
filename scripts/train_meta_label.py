import argparse
import asyncio
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aiosqlite

from config.logger import logger
from config.settings import ConfigManager
from domain.meta_label import MetaLabelRow, label_from_reason
from modeling.artifacts import ArtifactRegistry
from modeling.meta_model import build_model, register_artifact
from strategy.signal_tracker import SignalTracker
from trading.ledger import PaperLedger

VECTOR_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%f+00:00"

MODEL_PARAMS: dict[str, Any] = {
    "model": "xgboost.XGBClassifier",
    "max_depth": 3,
    "n_estimators": 200,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "random_state": 42,
}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train the meta-label model on resolved signals.")
    parser.add_argument("--symbol", default="", help="Train one symbol instead of the universe.")
    parser.add_argument("--timeframe", default="", help="Train one timeframe.")
    parser.add_argument(
        "--min-samples", type=int, default=0, help="Override the minimum labeled rows."
    )
    parser.add_argument("--version", default="", help="Explicit artifact version name.")
    return parser.parse_args()


def _canonical_stamp(raw: str) -> str:
    try:
        moment = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return raw
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).strftime(VECTOR_TIMESTAMP_FORMAT)


def _confidences(tracker: SignalTracker) -> dict[str, tuple[float, str, str, str]]:
    entries: dict[str, tuple[float, str, str, str]] = {}
    for signal_id, payload in tracker.history.items():
        if not isinstance(payload, dict):
            continue
        details = payload.get("details")
        if not isinstance(details, dict):
            continue
        confidence = details.get("confidence")
        symbol = details.get("symbol")
        timeframe = details.get("timeframe")
        candle_time = details.get("candle_time")
        if confidence is None or not symbol or not timeframe or not candle_time:
            continue
        entries[str(signal_id)] = (
            float(confidence),
            str(symbol),
            str(timeframe),
            _canonical_stamp(str(candle_time)),
        )
    return entries


async def _stored_vectors(
    store_path: Path, keys: list[tuple[str, str, str, str]]
) -> dict[str, tuple[dict[str, float], str]]:
    vectors: dict[str, tuple[dict[str, float], str]] = {}
    if not keys or not store_path.exists():
        return vectors
    connection = await aiosqlite.connect(store_path)
    try:
        for signal_id, symbol, timeframe, candle_time in keys:
            cursor = await connection.execute(
                "SELECT feature_list_json, values_json, feature_set_hash FROM feature_vectors "
                "WHERE symbol = ? AND timeframe = ? AND candle_time_utc = ?",
                (symbol, timeframe, candle_time),
            )
            row = await cursor.fetchone()
            await cursor.close()
            if row is None:
                continue
            try:
                feature_list = json.loads(str(row[0]))
                values = json.loads(str(row[1]))
            except (TypeError, ValueError):
                continue
            if not isinstance(feature_list, list) or not isinstance(values, dict):
                continue
            vector: dict[str, float] = {}
            for name in feature_list:
                value = values.get(str(name))
                if value is None:
                    vector = {}
                    break
                number = float(value)
                if not math.isfinite(number):
                    vector = {}
                    break
                vector[str(name)] = number
            if vector:
                vectors[signal_id] = (vector, str(row[2]))
    finally:
        await connection.close()
    return vectors


async def collect_rows(min_samples: int) -> tuple[list[MetaLabelRow], dict[str, int]]:
    config = ConfigManager()
    ledger = PaperLedger()
    resolutions = await ledger.load_labeled_resolutions()
    tracker = SignalTracker()
    entries = _confidences(tracker)
    keys: list[tuple[str, str, str, str]] = []
    for resolution in resolutions:
        entry = entries.get(resolution["signal_id"])
        if entry is None:
            continue
        if label_from_reason(resolution["exit_reason"]) is None:
            continue
        keys.append((resolution["signal_id"], entry[1], entry[2], entry[3]))
    store_path = Path(str(config.get("feature_store_path", "runs/feature_store.db")))
    vectors = await _stored_vectors(store_path, keys)
    rows: list[MetaLabelRow] = []
    row_hashes: list[str] = []
    for resolution in resolutions:
        signal_id = resolution["signal_id"]
        entry = entries.get(signal_id)
        if entry is None:
            continue
        stored = vectors.get(signal_id)
        if stored is None:
            continue
        vector, feature_hash = stored
        label = label_from_reason(resolution["exit_reason"])
        if label is None:
            continue
        rows.append(
            MetaLabelRow(
                symbol=entry[1],
                timeframe=entry[2],
                candle_time=entry[3],
                confidence=entry[0],
                direction=resolution["side"],
                label=label,
                values=vector,
            )
        )
        row_hashes.append(feature_hash)
    counts: dict[str, int] = {}
    for row in rows:
        key = f"{row.symbol}|{row.timeframe}"
        counts[key] = counts.get(key, 0) + 1
    grouped: dict[tuple[str, str, str], list[MetaLabelRow]] = {}
    for row, feature_hash in zip(rows, row_hashes, strict=True):
        grouped.setdefault((row.symbol, row.timeframe, feature_hash), []).append(row)
    limited: list[MetaLabelRow] = []
    for symbol_timeframe in sorted({(row.symbol, row.timeframe) for row in rows}):
        candidates = [
            (feature_hash, group)
            for (symbol, timeframe, feature_hash), group in grouped.items()
            if (symbol, timeframe) == symbol_timeframe
        ]
        candidates.sort(key=lambda item: (-len(item[1]), item[0]))
        chosen_hash, chosen = candidates[0]
        for feature_hash, group in candidates:
            if feature_hash != chosen_hash:
                logger.warning(
                    f"skipped meta-label group {symbol_timeframe[0]}-{symbol_timeframe[1]} "
                    f"hash {feature_hash}: {len(group)} rows not selected"
                )
        if len(chosen) >= min_samples:
            limited.extend(chosen)
        else:
            logger.warning(
                f"skipped meta-label group {symbol_timeframe[0]}-{symbol_timeframe[1]} "
                f"hash {chosen_hash}: {len(chosen)} rows below {min_samples}"
            )
    return limited, counts


def train_one(rows: list[MetaLabelRow], version: str | None) -> Path:
    registry = ArtifactRegistry()
    model, fit = build_model(rows)
    return register_artifact(registry, rows, model, fit, MODEL_PARAMS, version)


async def run(args: argparse.Namespace) -> int:
    config = ConfigManager()
    min_samples = args.min_samples or int(config.get("meta_label_min_samples", 300))
    rows, counts = await collect_rows(min_samples)
    print(f"labeled rows available: {len(rows)}")
    print(f"minimum required: {min_samples}")
    grouped: dict[tuple[str, str], list[MetaLabelRow]] = {}
    for row in rows:
        grouped.setdefault((row.symbol, row.timeframe), []).append(row)
    if not grouped:
        print("no group reached the minimum sample count")
        return 1
    trained = 0
    for (symbol, timeframe), group in sorted(grouped.items()):
        if args.symbol and symbol != args.symbol:
            continue
        if args.timeframe and timeframe != args.timeframe:
            continue
        if len(group) < min_samples:
            print(f"skip {symbol}-{timeframe}: {len(group)} labeled rows below {min_samples}")
            continue
        path = train_one(group, args.version or None)
        trained += 1
        print(f"trained {symbol}-{timeframe}: {len(group)} rows, artifact {path.name}")
    if trained == 0:
        print("no artifact trained")
        return 1
    print(f"artifacts written: {trained}")
    return 0


def main() -> int:
    args = _parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
