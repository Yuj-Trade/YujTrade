import argparse
import asyncio
import math
import random
import re
import sqlite3
import sys
import tempfile
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtesting.trial_registry import TrialRegistry
from config.logger import logger

STUDY_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MINIMUM_ROWS = 200
MODEL_TYPES = ("lstm", "xgboost")


@dataclass(frozen=True)
class TrialOutcome:
    params: dict
    sharpe: float
    n_obs: int
    returns: list[float]
    objective: float | None = None
    series_kind: str = "legacy"


ObjectiveFn = Callable[[int], TrialOutcome]
ObjectiveFactory = Callable[[], ObjectiveFn | None]


class _SampleTrial:
    def __init__(self, seed: int) -> None:
        self._rng = random.Random(seed)
        self.params: dict = {}

    def suggest_int(self, name, low, high, step=1):
        choices = list(range(int(low), int(high) + 1, int(step)))
        value = self._rng.choice(choices)
        self.params[name] = value
        return value

    def suggest_float(self, name, low, high, log=False):
        if log:
            value = math.exp(self._rng.uniform(math.log(float(low)), math.log(float(high))))
        else:
            value = self._rng.uniform(float(low), float(high))
        self.params[name] = value
        return value

    def suggest_categorical(self, name, choices):
        value = self._rng.choice(list(choices))
        self.params[name] = value
        return value

    def report(self, value, step=None) -> None:
        return None

    def should_prune(self) -> bool:
        return False


def _resolve_store_path(store_path) -> Path:
    if store_path is not None:
        return Path(store_path)
    from config.settings import ConfigManager

    return Path(ConfigManager().get("ohlcv_store_path", "runs/ohlcv.db"))


def _resolve_limit(timeframe: str) -> int:
    from config.settings import ConfigManager

    limits = ConfigManager().get(
        "model_data_limits", {"1h": 2000, "4h": 1500, "1d": 1000, "1w": 500, "1M": 300}
    )
    return int(limits.get(timeframe, 2000))


def _load_stored_candles(store_path, symbol, timeframe, limit):
    path = Path(store_path)
    if not path.exists():
        return None
    try:
        connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            rows = connection.execute(
                "SELECT ts, open, high, low, close, volume FROM candles "
                "WHERE symbol = ? AND timeframe = ? ORDER BY ts DESC LIMIT ?",
                (str(symbol).upper(), timeframe, int(limit)),
            ).fetchall()
        finally:
            connection.close()
    except (OSError, sqlite3.Error) as exc:
        logger.warning(f"Stored candles unreadable ({exc}); treating as insufficient data.")
        return None
    if not rows:
        return None
    frame = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    frame = frame.sort_values("timestamp", ignore_index=True)
    frame.index = pd.to_datetime(frame.pop("timestamp"), unit="s", utc=True)
    frame.index.name = "timestamp"
    return frame


def _construct_optimizer(symbol, timeframe, model_type, data, artifact_root, n_trials):
    from modeling.optimization import HyperparameterOptimizer

    async def _make():
        return HyperparameterOptimizer(
            symbol=symbol,
            timeframe=timeframe,
            data=data,
            model_type=model_type,
            n_trials=n_trials,
            artifact_root=artifact_root,
            trial_registry_path=str(Path(artifact_root) / "trial_registry.db"),
        )

    return asyncio.run(_make())


def _build_default_objective(
    symbol,
    timeframe,
    model_type,
    data,
    artifact_root,
    optimizer=None,
    model_class=None,
) -> ObjectiveFn:
    from backtesting.walk_forward import WalkForwardValidator
    from domain.validation_stats import sharpe
    from modeling.models import LSTMModel, XGBoostModel
    from modeling.optimization import HyperparameterOptimizer, purged_objective_score

    if model_class is None:
        model_class = {"lstm": LSTMModel, "xgboost": XGBoostModel}[model_type]
    root = Path(artifact_root)

    def objective(index: int) -> TrialOutcome:
        trial = _SampleTrial(index)
        if model_type == "lstm":
            params = optimizer._define_lstm_search_space(trial)
            sequence_length = int(params.pop("sequence_length"))
        else:
            params = optimizer._define_xgboost_search_space(trial)
            sequence_length = 0
        validator = WalkForwardValidator(
            folds=optimizer.folds,
            min_train_fraction=0.6,
            sequence_length=sequence_length,
        )
        sharpes: list[float] = []
        returns_all: list[float] = []
        for fold in validator.split(data):
            fold_dir = root / f"trial-{index}-fold-{fold.index}"
            model = model_class(
                symbol=symbol, timeframe=timeframe, model_path=str(fold_dir), **params
            )
            if sequence_length and hasattr(model, "sequence_length"):
                model.sequence_length = sequence_length
            try:
                trained = model.fit(fold.train)
                if not trained:
                    sharpes.append(-1.0)
                    continue
                series = HyperparameterOptimizer._default_validation_series(
                    model, fold.train, fold.test
                )
                score = HyperparameterOptimizer._default_validation_score(
                    model, fold.train, fold.test, series
                )
            finally:
                cleanup = getattr(model, "cleanup", None)
                if callable(cleanup):
                    cleanup()
            finite_series = [float(value) for value in series if math.isfinite(float(value))]
            returns_all.extend(finite_series)
            sharpes.append(float(score) if math.isfinite(float(score)) else -1.0)
        return TrialOutcome(
            params=params,
            sharpe=float(sharpe(returns_all)),
            n_obs=len(returns_all),
            returns=returns_all,
            objective=float(purged_objective_score(sharpes)),
            series_kind="walk_forward_oos",
        )

    return objective


def _default_objective_factory(
    *,
    symbol="BTC/USDT",
    timeframe="1h",
    model_type="xgboost",
    store_path=None,
    artifact_root=None,
    n_trials=1,
    _data=None,
    _optimizer=None,
    _model_class=None,
) -> ObjectiveFn | None:
    data = (
        _data
        if _data is not None
        else _load_stored_candles(
            _resolve_store_path(store_path), symbol, timeframe, _resolve_limit(timeframe)
        )
    )
    if data is None or len(data) < MINIMUM_ROWS:
        return None
    root = (
        Path(artifact_root)
        if artifact_root is not None
        else Path(tempfile.mkdtemp(prefix="yujtrade-trial-"))
    )
    optimizer = (
        _optimizer
        if _optimizer is not None
        else _construct_optimizer(symbol, timeframe, model_type, data, root, n_trials)
    )
    return _build_default_objective(
        symbol=symbol,
        timeframe=timeframe,
        model_type=model_type,
        data=data,
        artifact_root=root,
        optimizer=optimizer,
        model_class=_model_class,
    )


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="Run a trial study and record it.")
    parser.add_argument("--study", required=True, help="Study identifier.")
    parser.add_argument("--trials", type=int, default=20, help="Number of trials (1-200).")
    parser.add_argument("--registry", default="runs/trial_registry.db", help="Trial registry path.")
    parser.add_argument("--symbol", default="BTC/USDT", help="Symbol for the default objective.")
    parser.add_argument("--timeframe", default="1h", help="Timeframe for the default objective.")
    parser.add_argument(
        "--model-type",
        default="xgboost",
        choices=MODEL_TYPES,
        help="Model type for the default objective.",
    )
    parser.add_argument(
        "--ohlcv-store-path",
        default=None,
        help="Local stored-candles database (default: ohlcv_store_path from config).",
    )
    parser.add_argument(
        "--artifact-root",
        default=None,
        help="Temporary artifact root for fold models (default: a temporary directory).",
    )
    args = parser.parse_args(argv)
    if not STUDY_PATTERN.match(args.study):
        parser.error("--study must be 1-64 characters of letters, digits, '_' or '-'")
    if not 1 <= args.trials <= 200:
        parser.error("--trials must be between 1 and 200")
    return args


async def _run(args, objective):
    registry = TrialRegistry(args.registry)
    await registry.initialize()
    for index in range(args.trials):
        outcome = objective(index)
        await registry.record(
            args.study,
            str(index),
            outcome.params,
            outcome.sharpe,
            outcome.n_obs,
            outcome.returns,
            objective=outcome.objective,
            series_kind=outcome.series_kind,
        )
    await registry.close()
    return 0


def main(argv=None, objective_factory=None) -> int:
    args = _parse_args(argv)
    if objective_factory is not None:
        objective = objective_factory()
        if objective is None:
            print(
                "No trial objective configured: inject an objective factory "
                "(main(objective_factory=...)); nothing was recorded."
            )
            return 2
        code = asyncio.run(_run(args, objective))
        logger.info(f"Recorded {args.trials} trial(s) for study {args.study}")
        return code
    if args.artifact_root is not None:
        context = nullcontext(Path(args.artifact_root))
    else:
        context = tempfile.TemporaryDirectory(prefix="yujtrade-trial-")
    with context as artifact_root:
        objective = _default_objective_factory(
            symbol=args.symbol,
            timeframe=args.timeframe,
            model_type=args.model_type,
            store_path=args.ohlcv_store_path,
            artifact_root=Path(artifact_root),
            n_trials=args.trials,
        )
        if objective is None:
            print("Insufficient stored candles for the default objective; nothing was recorded.")
            return 2
        code = asyncio.run(_run(args, objective))
    logger.info(f"Recorded {args.trials} trial(s) for study {args.study}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
