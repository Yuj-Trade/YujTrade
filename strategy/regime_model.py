import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

from common.artifact_cache import ArtifactCache, artifact_fingerprint
from config.logger import logger
from domain.regime_hmm import HMMParameters, filter_states, fit_regime
from modeling.artifacts import ArtifactRegistry

REGIME_MODEL_TYPE = "regime_hmm"
MODES = ("heuristic", "hmm_shadow", "hmm")
SIDECAR_FILE = "regime_hmm.json"
REALIZED_VOL_WINDOW = 20


def build_observations(
    data: pd.DataFrame, window: int = REALIZED_VOL_WINDOW
) -> list[tuple[float, float]]:
    if data is None or data.empty or "close" not in data:
        return []
    closes = pd.to_numeric(data["close"], errors="coerce").dropna().tolist()
    if len(closes) < 3:
        return []
    log_returns = [
        math.log(closes[index] / closes[index - 1])
        for index in range(1, len(closes))
        if closes[index] > 0.0 and closes[index - 1] > 0.0
    ]
    observations: list[tuple[float, float]] = []
    for index in range(len(log_returns)):
        start = max(0, index + 1 - window)
        sample = log_returns[start : index + 1]
        if len(sample) < 2:
            continue
        mean = sum(sample) / len(sample)
        variance = sum((value - mean) ** 2 for value in sample) / len(sample)
        observations.append((log_returns[index], math.log(max(math.sqrt(variance), 1e-8))))
    return observations


def _artifact_dir(registry: ArtifactRegistry, symbol: str, timeframe: str) -> Path | None:
    try:
        return registry.current_dir(REGIME_MODEL_TYPE, symbol, timeframe)
    except Exception as exc:
        logger.debug(f"Regime artifact lookup failed for {symbol}-{timeframe}: {exc}")
        return None


def _load_parameters(directory: Path) -> HMMParameters | None:
    path = directory / SIDECAR_FILE
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning(f"Regime artifact unreadable: {exc}")
        return None
    try:
        mean_pair = tuple(float(value) for value in payload["observation_mean"])
        deviation_pair = tuple(float(value) for value in payload["observation_deviation"])
    except (KeyError, TypeError, ValueError):
        logger.warning("regime artifact lacks standardization statistics; retrain")
        return None
    if (
        len(mean_pair) != 2
        or len(deviation_pair) != 2
        or not all(math.isfinite(value) for value in mean_pair + deviation_pair)
        or any(value == 0.0 for value in deviation_pair)
    ):
        logger.warning("regime artifact lacks standardization statistics; retrain")
        return None
    try:
        return HMMParameters(
            means=tuple(tuple(row) for row in payload["means"]),
            variances=tuple(tuple(row) for row in payload["variances"]),
            transitions=tuple(tuple(row) for row in payload["transitions"]),
            initial=tuple(payload["initial"]),
            log_likelihood_threshold=float(payload["log_likelihood_threshold"]),
            state_names=tuple(payload["state_names"]),
            observation_mean=(mean_pair[0], mean_pair[1]),
            observation_deviation=(deviation_pair[0], deviation_pair[1]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        logger.warning(f"Regime artifact parameters invalid: {exc}")
        return None


class RegimeService:
    def __init__(self, config_manager: Any) -> None:
        mode = str(config_manager.get("regime_mode", "heuristic")).strip().lower()
        if mode not in MODES:
            raise ValueError(f"regime_mode must be one of {MODES}")
        self.mode = mode
        self.states = int(config_manager.get("regime_states", 3))
        self.iterations = int(config_manager.get("regime_em_iterations", 100))
        self.unknown_percentile = float(config_manager.get("regime_unknown_percentile", 1.0))
        self.unknown_size_multiplier = float(
            config_manager.get("regime_unknown_size_multiplier", 0.5)
        )
        self.min_samples = int(config_manager.get("regime_min_samples_per_state", 50))
        self.multiplier_min = float(config_manager.get("regime_multiplier_min", 0.5))
        self.multiplier_max = float(config_manager.get("regime_multiplier_max", 1.5))
        self.filter_window = int(config_manager.get("regime_filter_window", 200))
        if self.filter_window < 2:
            raise ValueError("regime_filter_window must be at least 2")
        self.registry = ArtifactRegistry()
        self._cache = ArtifactCache(
            refresh_seconds=float(config_manager.get("artifact_refresh_seconds", 300))
        )
        self._states: dict[tuple[str, str], str] = {}

    def parameters_for(self, symbol: str, timeframe: str) -> HMMParameters | None:
        key = (symbol, timeframe)
        directory = _artifact_dir(self.registry, symbol, timeframe)
        fingerprint = artifact_fingerprint(directory, SIDECAR_FILE)

        def loader():
            current = _artifact_dir(self.registry, symbol, timeframe)
            return None if current is None else _load_parameters(current)

        return self._cache.get(key, loader, fingerprint)

    def resolve(
        self,
        data: pd.DataFrame,
        heuristic: dict[str, Any],
        symbol: str,
        timeframe: str,
    ) -> dict[str, Any]:
        if self.mode == "heuristic":
            return heuristic
        observations = build_observations(data)
        parameters = self.parameters_for(symbol, timeframe)
        if parameters is None or len(observations) < 2:
            if self.mode == "hmm":
                resolved = dict(heuristic)
                resolved["hmm_state"] = ""
                resolved["hmm_confidence"] = 0.0
                resolved["hmm_unknown"] = True
                return resolved
            logger.info(
                "regime_shadow: "
                f"symbol={symbol} timeframe={timeframe} "
                f"heuristic={heuristic.get('market_type')} "
                f"hmm_state=unavailable hmm_unknown=True"
            )
            return dict(heuristic)
        windowed = observations[-self.filter_window :]
        path = filter_states(
            windowed,
            parameters,
            parameters.observation_mean,
            parameters.observation_deviation,
        )
        latest = path[-1] if path else {"state": "", "confidence": 0.0, "unknown": True}
        if self.mode == "hmm_shadow":
            logger.info(
                "regime_shadow: "
                f"symbol={symbol} timeframe={timeframe} "
                f"heuristic={heuristic.get('market_type')} "
                f"hmm_state={latest['state']} "
                f"hmm_confidence={float(latest['confidence']):.4f} "
                f"hmm_unknown={bool(latest['unknown'])}"
            )
            return dict(heuristic)
        resolved = dict(heuristic)
        resolved["hmm_state"] = str(latest["state"])
        resolved["hmm_confidence"] = float(latest["confidence"])
        resolved["hmm_unknown"] = bool(latest["unknown"])
        self._states[(symbol, timeframe)] = str(latest["state"])
        return resolved

    def has_artifact(self, symbol: str, timeframe: str) -> bool:
        return self.parameters_for(symbol, timeframe) is not None

    def last_state(self, symbol: str, timeframe: str) -> str:
        return self._states.get((symbol, timeframe), "")

    def multiplier_for(self, symbol: str, timeframe: str) -> float:
        if self.mode != "hmm":
            return 1.0
        state = self._states.get((symbol, timeframe), "")
        if not state:
            return 1.0
        directory = _artifact_dir(self.registry, symbol, timeframe)
        metadata = self._cache.get(
            ("multipliers", symbol, timeframe),
            lambda: self._read_multipliers(symbol, timeframe),
            artifact_fingerprint(directory, "metadata.json"),
        )
        if not metadata:
            return 1.0
        value = metadata.get(state)
        if value is None:
            return 1.0
        try:
            number = float(value)
        except (TypeError, ValueError):
            return 1.0
        if not math.isfinite(number):
            return 1.0
        return number

    def _read_multipliers(self, symbol: str, timeframe: str) -> dict[str, float]:
        directory = _artifact_dir(self.registry, symbol, timeframe)
        if directory is None:
            return {}
        payload = self.registry.read_metadata(REGIME_MODEL_TYPE, symbol, timeframe)
        if not isinstance(payload, dict):
            return {}
        metrics = payload.get("oos_metrics")
        if not isinstance(metrics, dict):
            return {}
        multipliers = metrics.get("state_multipliers")
        if not isinstance(multipliers, dict):
            return {}
        result: dict[str, float] = {}
        for name, value in multipliers.items():
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(number):
                result[str(name)] = number
        return result

    def fit(self, data: pd.DataFrame) -> tuple[HMMParameters, float, float]:
        observations = build_observations(data)
        if len(observations) < self.states:
            raise ValueError("not enough observations for the regime states")
        return fit_regime(observations, self.states, self.iterations, self.unknown_percentile)
