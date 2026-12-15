import argparse
import asyncio
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtesting.trial_registry import TrialRegistry
from config.logger import logger

STUDY_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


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


def _default_objective_factory() -> ObjectiveFn | None:
    return None


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="Run a trial study and record it.")
    parser.add_argument("--study", required=True, help="Study identifier.")
    parser.add_argument("--trials", type=int, default=20, help="Number of trials (1-200).")
    parser.add_argument("--registry", default="runs/trial_registry.db", help="Trial registry path.")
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
    factory = objective_factory if objective_factory is not None else _default_objective_factory
    objective = factory()
    if objective is None:
        print(
            "No trial objective configured: inject an objective factory "
            "(main(objective_factory=...)); nothing was recorded."
        )
        return 2
    code = asyncio.run(_run(args, objective))
    logger.info(f"Recorded {args.trials} trial(s) for study {args.study}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
