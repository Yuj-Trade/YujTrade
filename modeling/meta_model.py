import json
import math
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from common.constants import TIME_FRAMES
from domain.meta_label import (
    AUX_FEATURES,
    CONFIDENCE_FEATURE,
    DIRECTION_FEATURE,
    TIMEFRAME_FEATURE,
    Calibrator,
    MetaLabelRow,
    ReliabilityBin,
    apply_calibrator,
    brier_score,
    isotonic_calibrate,
    platt_calibrate,
    reliability_bins,
    split_counts,
)
from modeling.artifacts import ArtifactRegistry, build_metadata

META_MODEL_TYPE = "meta_label"
ARTIFACT_ROOT = "artifacts"
MODEL_FILE = "meta_label.ubj"
SIDECAR_FILE = "meta_label.json"
CALIBRATION_MIN_ROWS = 300
PLATT_ITERATIONS = 500
PLATT_RATE = 0.1


def base_feature_names(rows: Iterable[MetaLabelRow]) -> list[str]:
    names: set[str] = set()
    for row in rows:
        names.update(key for key in row.values if math.isfinite(float(row.values[key])))
    return sorted(names)


def feature_columns(base_features: Sequence[str]) -> list[str]:
    return sorted(base_features) + sorted(AUX_FEATURES)


def _timeframe_code(timeframe: str) -> float:
    frames = list(TIME_FRAMES)
    if timeframe in frames:
        return float(frames.index(timeframe))
    return float(len(frames))


def _direction_code(direction: str) -> float:
    return 1.0 if direction.lower() in {"buy", "long"} else -1.0


def design_row(row: MetaLabelRow, feature_list: Sequence[str]) -> list[float]:
    record: dict[str, float] = {}
    for name in feature_list:
        if name == CONFIDENCE_FEATURE:
            record[name] = float(row.confidence)
        elif name == DIRECTION_FEATURE:
            record[name] = _direction_code(row.direction)
        elif name == TIMEFRAME_FEATURE:
            record[name] = _timeframe_code(row.timeframe)
        else:
            value = row.values.get(name)
            if value is None or not math.isfinite(float(value)):
                raise ValueError(f"feature {name} is missing or not finite")
            record[name] = float(value)
    return [record[name] for name in feature_list]


def design_matrix(rows: Sequence[MetaLabelRow], feature_list: Sequence[str]) -> np.ndarray:
    if not rows:
        return np.zeros((0, len(feature_list)), dtype=float)
    matrix = [design_row(row, feature_list) for row in rows]
    return np.asarray(matrix, dtype=float)


@dataclass(frozen=True)
class MetaLabelFit:
    symbol: str
    timeframe: str
    feature_list: tuple[str, ...]
    train_window: tuple[str, str]
    train_count: int
    calibration_count: int
    evaluation_count: int
    calibration_method: str
    brier: float
    feature_set_hash: str
    bins: tuple[ReliabilityBin, ...]
    positive_rate: float
    store_feature_set_hash: str = ""


class MetaLabelModel:
    def __init__(
        self,
        booster: XGBClassifier,
        calibrator: Calibrator,
        feature_list: Sequence[str],
        fit: MetaLabelFit,
    ) -> None:
        self.booster = booster
        self.calibrator = calibrator
        self.feature_list = tuple(feature_list)
        self.fit = fit

    def raw_probability(self, feature_list: Sequence[str], values: Mapping[str, float]) -> float:
        missing = [name for name in self.feature_list if name not in values]
        if missing:
            raise ValueError(f"missing model features: {missing}")
        frame = np.asarray([[float(values[name]) for name in self.feature_list]])
        prediction = self.booster.predict_proba(frame)
        return float(prediction[0][1])

    def probability(self, feature_list: Sequence[str], values: Mapping[str, float]) -> float:
        raw = self.raw_probability(feature_list, values)
        return apply_calibrator(self.calibrator, raw)


def build_model(rows: Sequence[MetaLabelRow]) -> tuple[MetaLabelModel, MetaLabelFit]:
    if not rows:
        raise ValueError("no labeled rows for the meta-label model")
    ordered = sorted(rows, key=lambda row: row.candle_time)
    base_features = base_feature_names(ordered)
    feature_list = feature_columns(base_features)
    train_count, calibration_count, evaluation_count = split_counts(len(ordered))
    if train_count <= 0 or train_count + calibration_count > len(ordered):
        raise ValueError("not enough rows for the time-ordered split")
    features = design_matrix(ordered, feature_list)
    labels = np.asarray([row.label for row in ordered], dtype=float)
    booster = XGBClassifier(
        max_depth=3,
        n_estimators=200,
        learning_rate=0.05,
        subsample=0.8,
        random_state=42,
    )
    booster.fit(features[:train_count], labels[:train_count])

    raw_calibration = [
        float(booster.predict_proba(features[index : index + 1])[0][1])
        for index in range(train_count, train_count + calibration_count)
    ]
    calibration_labels = [
        int(labels[index]) for index in range(train_count, train_count + calibration_count)
    ]
    if len(raw_calibration) >= CALIBRATION_MIN_ROWS:
        calibrator = isotonic_calibrate(raw_calibration, calibration_labels)
        method = "isotonic"
    elif raw_calibration:
        calibrator = platt_calibrate(
            raw_calibration, calibration_labels, PLATT_ITERATIONS, PLATT_RATE
        )
        method = "platt"
    else:
        calibrator = Calibrator(kind="platt", slope=1.0, intercept=0.0)
        method = "platt"

    evaluation_probs = [
        float(booster.predict_proba(features[index : index + 1])[0][1])
        for index in range(train_count + calibration_count, len(ordered))
    ]
    evaluation_labels = [
        int(labels[index]) for index in range(train_count + calibration_count, len(ordered))
    ]
    calibrated_probs = [apply_calibrator(calibrator, value) for value in evaluation_probs]
    score = brier_score(calibrated_probs, evaluation_labels)
    bins = reliability_bins(calibrated_probs, evaluation_labels)
    positive_rate = sum(labels) / len(labels) if len(labels) else 0.0
    from features.feature_store import canonical_feature_set_hash

    fit = MetaLabelFit(
        symbol=ordered[0].symbol,
        timeframe=ordered[0].timeframe,
        feature_list=tuple(feature_list),
        train_window=(ordered[0].candle_time, ordered[-1].candle_time),
        train_count=train_count,
        calibration_count=calibration_count,
        evaluation_count=evaluation_count,
        calibration_method=method,
        brier=score,
        feature_set_hash=canonical_feature_set_hash(list(feature_list)),
        bins=tuple(bins),
        positive_rate=float(positive_rate),
        store_feature_set_hash=canonical_feature_set_hash(list(base_features)),
    )
    return MetaLabelModel(booster, calibrator, feature_list, fit), fit


def fit_payload(fit: MetaLabelFit, calibrator: Calibrator) -> dict[str, Any]:
    return {
        "symbol": fit.symbol,
        "timeframe": fit.timeframe,
        "feature_list": list(fit.feature_list),
        "train_window": list(fit.train_window),
        "train_count": fit.train_count,
        "calibration_count": fit.calibration_count,
        "evaluation_count": fit.evaluation_count,
        "calibration_method": fit.calibration_method,
        "brier": fit.brier,
        "feature_set_hash": fit.feature_set_hash,
        "store_feature_set_hash": fit.store_feature_set_hash,
        "positive_rate": fit.positive_rate,
        "reliability_bins": [
            {
                "index": item.index,
                "count": item.count,
                "mean_prediction": item.mean_prediction,
                "observed_rate": item.observed_rate,
            }
            for item in fit.bins
        ],
        "calibrator": {
            "kind": calibrator.kind,
            "points": [list(item) for item in calibrator.points],
            "slope": calibrator.slope,
            "intercept": calibrator.intercept,
        },
    }


def save_model(model: MetaLabelModel, directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    model_path = directory / MODEL_FILE
    model.booster.save_model(str(model_path))
    sidecar = directory / SIDECAR_FILE
    sidecar.write_text(
        json.dumps(fit_payload(model.fit, model.calibrator), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return [model_path, sidecar]


def load_model(directory: Path) -> MetaLabelModel:
    sidecar = directory / SIDECAR_FILE
    if not sidecar.is_file():
        raise FileNotFoundError(f"meta-label sidecar missing: {sidecar}")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    calibrator_payload = payload.get("calibrator") or {}
    calibrator = Calibrator(
        kind=str(calibrator_payload.get("kind", "platt")),
        points=tuple(
            (float(item[0]), float(item[1])) for item in calibrator_payload.get("points", [])
        ),
        slope=float(calibrator_payload.get("slope", 1.0)),
        intercept=float(calibrator_payload.get("intercept", 0.0)),
    )
    if not payload.get("store_feature_set_hash"):
        raise ValueError("meta-label artifact lacks store_feature_set_hash; retrain")
    feature_list = [str(name) for name in payload.get("feature_list", [])]
    booster = XGBClassifier()
    booster.load_model(str(directory / MODEL_FILE))
    fit = MetaLabelFit(
        symbol=str(payload.get("symbol", "")),
        timeframe=str(payload.get("timeframe", "")),
        feature_list=tuple(feature_list),
        train_window=tuple(str(item) for item in payload.get("train_window", ("", ""))),
        train_count=int(payload.get("train_count", 0)),
        calibration_count=int(payload.get("calibration_count", 0)),
        evaluation_count=int(payload.get("evaluation_count", 0)),
        calibration_method=str(payload.get("calibration_method", "platt")),
        brier=float(payload.get("brier", 0.0)),
        feature_set_hash=str(payload.get("feature_set_hash", "")),
        bins=tuple(
            ReliabilityBin(
                index=int(item["index"]),
                count=int(item["count"]),
                mean_prediction=float(item["mean_prediction"]),
                observed_rate=float(item["observed_rate"]),
            )
            for item in payload.get("reliability_bins", [])
        ),
        positive_rate=float(payload.get("positive_rate", 0.0)),
        store_feature_set_hash=str(payload.get("store_feature_set_hash", "")),
    )
    return MetaLabelModel(booster, calibrator, feature_list, fit)


def training_metadata(
    rows: Sequence[MetaLabelRow],
    fit: MetaLabelFit,
    params: dict[str, Any],
    sources: Sequence[Path] | None = None,
) -> dict[str, Any]:
    index = pd.DatetimeIndex(pd.to_datetime([row.candle_time for row in rows], utc=True))
    frame = pd.DataFrame({"label": [row.label for row in rows]}, index=index)
    oos: dict[str, Any] = {
        "brier_score": fit.brier,
        "calibration_method": fit.calibration_method,
        "train_count": fit.train_count,
        "calibration_count": fit.calibration_count,
        "evaluation_count": fit.evaluation_count,
        "train_window_start": fit.train_window[0],
        "train_window_end": fit.train_window[1],
        "feature_set_hash": fit.feature_set_hash,
        "store_feature_set_hash": fit.store_feature_set_hash,
        "positive_rate": fit.positive_rate,
        "reliability_bins": [
            {
                "index": item.index,
                "count": item.count,
                "mean_prediction": item.mean_prediction,
                "observed_rate": item.observed_rate,
            }
            for item in fit.bins
        ],
    }
    metadata = build_metadata(
        frame, list(fit.feature_list), params, oos, source_files=list(sources or [])
    )
    return metadata


def register_artifact(
    registry: ArtifactRegistry,
    rows: Sequence[MetaLabelRow],
    model: MetaLabelModel,
    fit: MetaLabelFit,
    params: dict[str, Any],
    version: str | None,
) -> Path:
    with tempfile.TemporaryDirectory(prefix="meta-label-") as staging_name:
        staging = Path(staging_name)
        sources = save_model(model, staging)
        metadata = training_metadata(rows, fit, params, sources)
        return registry.create_version(
            META_MODEL_TYPE,
            model.fit.symbol,
            model.fit.timeframe,
            sources,
            metadata=metadata,
            version=version,
        )
