import asyncio
import math
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

from backtesting.trial_registry import TrialRegistry
from backtesting.walk_forward import (
    CPCV_SCHEME,
    WALK_FORWARD_SCHEME,
    WalkForwardValidator,
)
from config.logger import logger
from config.settings import ConfigManager
from domain.validation_stats import (
    deflated_sharpe,
    expected_max_sharpe,
    kurtosis,
    pbo_cscv,
    sharpe,
    skewness,
)
from modeling.artifacts import ArtifactRegistry, build_metadata
from modeling.models import LSTMModel, XGBoostModel


class HyperparameterOptimizer:
    def __init__(
        self,
        symbol: str,
        timeframe: str,
        data: pd.DataFrame,
        model_type="lstm",
        n_trials=50,
        folds: int = 3,
        artifact_root: str | Path = "artifacts",
        validation_runner: Callable[[object, pd.DataFrame], float] | None = None,
        validation_scheme: str = "",
        cpcv_groups: int = 0,
        cpcv_test_groups: int = 0,
        cpcv_embargo_pct: float = -1.0,
        pbo_splits: int = 0,
        dsr_min_confidence: float = -1.0,
        trial_registry_path: str | Path = "",
        label_horizon: int = 1,
    ):
        self.symbol = symbol
        self.timeframe = timeframe
        self.data = data
        self.model_type = model_type.lower()
        self.n_trials = n_trials
        self.folds = folds
        self.artifact_root = Path(artifact_root)
        self.validation_runner = validation_runner
        self.loop = asyncio.get_running_loop()
        self.study_id = f"{symbol.lower().replace('/', '')}-{timeframe}-{self.model_type}"
        registry_path = (
            Path(trial_registry_path)
            if trial_registry_path
            else Path(str(ConfigManager.DEFAULT_CONFIG["trial_registry_path"]))
        )
        self.registry = TrialRegistry(registry_path)
        scheme = (
            str(
                validation_scheme
                if validation_scheme
                else ConfigManager.DEFAULT_CONFIG["validation_scheme"]
            )
            .strip()
            .lower()
        )
        if scheme not in (WALK_FORWARD_SCHEME, CPCV_SCHEME):
            raise ValueError("validation_scheme must be walk_forward or cpcv")
        self.validation_scheme = scheme
        self.cpcv_groups = (
            int(cpcv_groups) if cpcv_groups else int(ConfigManager.DEFAULT_CONFIG["cpcv_groups"])
        )
        self.cpcv_test_groups = (
            int(cpcv_test_groups)
            if cpcv_test_groups
            else int(ConfigManager.DEFAULT_CONFIG["cpcv_test_groups"])
        )
        self.cpcv_embargo_pct = (
            float(cpcv_embargo_pct)
            if cpcv_embargo_pct >= 0.0
            else float(ConfigManager.DEFAULT_CONFIG["cpcv_embargo_pct"])
        )
        self.pbo_splits = (
            int(pbo_splits) if pbo_splits else int(ConfigManager.DEFAULT_CONFIG["pbo_splits"])
        )
        self.dsr_min_confidence = (
            float(dsr_min_confidence)
            if dsr_min_confidence >= 0.0
            else float(ConfigManager.DEFAULT_CONFIG["dsr_min_confidence"])
        )
        self.study_stats: dict[str, Any] | None = None
        self.label_horizon = int(label_horizon)

        try:
            import optuna

            self.optuna = optuna
        except ImportError:
            self.optuna = None
            logger.error("Optuna is not installed. Install it to use HyperparameterOptimizer.")

    def _define_lstm_search_space(self, trial):
        return {
            "units": trial.suggest_int("units", 32, 256, step=32),
            "lr": trial.suggest_float("lr", 1e-5, 1e-2, log=True),
            "sequence_length": trial.suggest_int("sequence_length", 20, 120, step=10),
        }

    def _define_xgboost_search_space(self, trial):
        return {
            "n_estimators": trial.suggest_int("n_estimators", 50, 500, step=50),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.3, log=True),
            "max_depth": trial.suggest_int("max_depth", 3, 10),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.6, 1.0),
            "min_child_weight": trial.suggest_int("min_child_weight", 1, 10),
        }

    async def _objective(self, trial):
        if not self.optuna:
            raise ImportError("Optuna is not installed.")
        if self.validation_scheme == CPCV_SCHEME:
            return await self._objective_cpcv(trial)

        try:
            if self.model_type == "lstm":
                params = self._define_lstm_search_space(trial)
                sequence_length = params.pop("sequence_length")
                model_class = LSTMModel
            elif self.model_type == "xgboost":
                params = self._define_xgboost_search_space(trial)
                sequence_length = 0
                model_class = XGBoostModel
            else:
                raise ValueError("Unsupported model type")
            validator = WalkForwardValidator(
                folds=self.folds,
                min_train_fraction=0.6,
                sequence_length=sequence_length,
            )
            run_id = f"trial-{trial.number}-{uuid.uuid4().hex[:8]}"
            registry = ArtifactRegistry(self.artifact_root)
            sharpes: list[float] = []
            for fold in validator.split(self.data):
                fold_dir = self.artifact_root / "fold-runs" / run_id / f"fold-{fold.index}"
                model = model_class(
                    symbol=self.symbol, timeframe=self.timeframe, model_path=str(fold_dir), **params
                )
                if sequence_length and hasattr(model, "sequence_length"):
                    model.sequence_length = sequence_length
                is_trained = await self.loop.run_in_executor(None, model.fit, fold.train)
                if not is_trained:
                    raise self.optuna.exceptions.TrialPruned()
                score = (
                    self.validation_runner(model, fold.test)
                    if self.validation_runner
                    else self._default_validation_score(model, fold.train, fold.test)
                )
                score = float(score) if math.isfinite(float(score)) else -1.0
                sharpes.append(score)
                source_files = list(fold_dir.glob("*"))
                fold_features = model.feature_engineer.create_features(fold.train)
                metadata = build_metadata(
                    fold.train,
                    list(fold_features.columns),
                    params,
                    {"sharpe": score},
                    source_files=source_files,
                )
                metadata["run_id"] = run_id
                metadata["fold"] = fold.index
                registry.create_version(
                    self.model_type,
                    self.symbol,
                    self.timeframe,
                    source_files,
                    metadata=metadata,
                    version=f"{run_id}-fold-{fold.index}",
                    update_current=False,
                )
                model.cleanup()
                trial.report(purged_objective_score(sharpes), step=fold.index)
                if trial.should_prune():
                    raise self.optuna.exceptions.TrialPruned()
            value = purged_objective_score(sharpes)
            await self._record_trial(trial, params, value, sharpes, len(sharpes))
            return value
        except Exception as e:
            logger.opt(exception=True).error(f"Trial {trial.number} failed: {e}")
            return -2.0

    async def _objective_cpcv(self, trial):
        if not self.optuna:
            raise ImportError("Optuna is not installed.")
        try:
            if self.model_type == "lstm":
                params = self._define_lstm_search_space(trial)
                sequence_length = params.pop("sequence_length")
                model_class = LSTMModel
            elif self.model_type == "xgboost":
                params = self._define_xgboost_search_space(trial)
                sequence_length = 0
                model_class = XGBoostModel
            else:
                raise ValueError("Unsupported model type")
            validator = WalkForwardValidator(
                label_horizon=self.label_horizon,
                sequence_length=sequence_length,
                validation_scheme=CPCV_SCHEME,
                cpcv_groups=self.cpcv_groups,
                cpcv_test_groups=self.cpcv_test_groups,
                cpcv_embargo_pct=self.cpcv_embargo_pct,
            )
            series: list[float] = []
            for path in validator.cpcv_paths(self.data):
                model = model_class(
                    symbol=self.symbol,
                    timeframe=self.timeframe,
                    model_path=str(
                        self.artifact_root
                        / "cpcv-runs"
                        / f"trial-{trial.number}"
                        / f"path-{path.index}"
                    ),
                    **params,
                )
                if sequence_length and hasattr(model, "sequence_length"):
                    model.sequence_length = sequence_length
                is_trained = await self.loop.run_in_executor(None, model.fit, path.train)
                if not is_trained:
                    raise self.optuna.exceptions.TrialPruned()
                path_series = self._default_validation_series(model, path.train, path.test)
                series.extend(float(value) for value in path_series)
                model.cleanup()
            value = float(sharpe(series))
            trial.report(value, step=len(series))
            await self._record_trial(trial, params, value, series, len(series))
            return value
        except Exception as e:
            logger.opt(exception=True).error(f"Trial {trial.number} failed: {e}")
            return -2.0

    async def _record_trial(
        self,
        trial: Any,
        params: dict[str, Any],
        value: float,
        returns: list[float],
        n_obs: int,
    ) -> None:
        try:
            await self.registry.initialize()
            await self.registry.record(
                self.study_id,
                str(trial.number),
                dict(params),
                float(value),
                int(n_obs),
                list(returns),
            )
        except Exception as exc:
            logger.debug(f"Trial registry record skipped: {exc}")

    async def study_statistics(self) -> dict[str, Any]:
        rows = await self.registry.trials(self.study_id)
        if not rows:
            return {}
        sharpes = [float(row["sharpe"]) for row in rows]
        best = max(rows, key=lambda row: float(row["sharpe"]))
        best_returns = [float(value) for value in best["returns"]]
        observations = int(best["n_obs"]) or len(best_returns)
        benchmark = expected_max_sharpe(len(rows), _variance(sharpes))
        stats: dict[str, Any] = {
            "trials": len(rows),
            "best_sharpe": float(best["sharpe"]),
            "sharpe_variance": _variance(sharpes),
            "expected_max_sharpe": benchmark,
            "deflated_sharpe": deflated_sharpe(
                float(best["sharpe"]),
                observations,
                skewness(best_returns),
                kurtosis(best_returns),
                benchmark,
            ),
            "dsr_min_confidence": self.dsr_min_confidence,
            "pbo": _pbo(rows, self.pbo_splits),
        }
        return stats

    @staticmethod
    def _default_validation_series(model, train: pd.DataFrame, test: pd.DataFrame) -> list[float]:
        if test.empty or "close" not in test:
            return []
        history = pd.concat([train.tail(500), test])
        predictions = []
        for index in range(len(test)):
            result = model.predict(history.iloc[: len(train.tail(500)) + index + 1])
            predictions.append(float(result[0].ravel()[0]) if result else float("nan"))
        actual = test["close"].to_numpy()
        previous = pd.Series(actual).shift(1).fillna(float(train["close"].iloc[-1])).to_numpy()
        returns = (actual - previous) / previous
        directions = (
            pd.Series(predictions).sub(previous).apply(lambda value: 1 if value > 0 else -1)
        )
        strategy_returns = returns * directions.to_numpy()
        return [float(value) for value in strategy_returns]

    @classmethod
    def _default_validation_score(cls, model, train: pd.DataFrame, test: pd.DataFrame) -> float:
        series = cls._default_validation_series(model, train, test)
        if not series:
            return -1.0
        std = float(pd.Series(series).std())
        return float(pd.Series(series).mean() / std * (len(series) ** 0.5)) if std else -1.0

    async def run(self):
        if not self.optuna:
            return {}, -1.0

        study = self.optuna.create_study(
            direction="maximize", pruner=self.optuna.pruners.MedianPruner()
        )

        def sync_objective_wrapper(trial):
            future = asyncio.run_coroutine_threadsafe(self._objective(trial), self.loop)
            return future.result()

        await self.loop.run_in_executor(
            None,
            lambda: study.optimize(sync_objective_wrapper, n_trials=self.n_trials, n_jobs=1),
        )

        pruned_trials = study.get_trials(
            deepcopy=False, states=[self.optuna.trial.TrialState.PRUNED]
        )
        complete_trials = study.get_trials(
            deepcopy=False, states=[self.optuna.trial.TrialState.COMPLETE]
        )

        logger.info("Study statistics: ")
        logger.info(f"  Number of finished trials: {len(study.trials)}")
        logger.info(f"  Number of pruned trials: {len(pruned_trials)}")
        logger.info(f"  Number of complete trials: {len(complete_trials)}")

        if not complete_trials:
            logger.error("No trials were completed successfully.")
            return {}, -1.0

        logger.info("Best trial:")
        trial = study.best_trial

        logger.info(f"  Value (Sharpe Ratio): {trial.value}")
        logger.info("  Params: ")
        for key, value in trial.params.items():
            logger.info(f"    {key}: {value}")

        self.study_stats = await self.study_statistics()
        if self.study_stats:
            logger.info(
                "Study statistics: "
                f"trials={self.study_stats.get('trials')} "
                f"deflated_sharpe={self.study_stats.get('deflated_sharpe')} "
                f"expected_max_sharpe={self.study_stats.get('expected_max_sharpe')} "
                f"pbo={self.study_stats.get('pbo')}"
            )
        else:
            logger.warning("Study statistics unavailable: no registry rows for this study")

        return trial.params, trial.value


def purged_objective_score(sharpes: list[float]) -> float:
    if not sharpes:
        return -1.0
    series = pd.Series(sharpes, dtype=float)
    return float(series.median() - 0.5 * series.std(ddof=0))


def _variance(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    return sum((value - mean) ** 2 for value in values) / (len(values) - 1)


def _pbo(rows: list[dict[str, Any]], splits: int) -> float | None:
    usable = [row for row in rows if len(row["returns"]) >= 4]
    if len(usable) < 2:
        return None
    length = len(usable[0]["returns"])
    if any(len(row["returns"]) != length for row in usable):
        return None
    if splits < 4 or splits % 2 != 0 or splits > length or length % splits != 0:
        return None
    matrix = [[row["returns"][step] for row in usable] for step in range(length)]
    try:
        return pbo_cscv(matrix, splits)
    except ValueError:
        return None
