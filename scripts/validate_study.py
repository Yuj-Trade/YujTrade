import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtesting.trial_registry import TrialRegistry
from config.settings import ConfigManager
from domain.validation_stats import (
    deflated_sharpe,
    expected_max_sharpe,
    kurtosis,
    pbo_cscv,
    skewness,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Report the validation statistics of a study.")
    parser.add_argument("--study", required=True, help="Study identifier.")
    parser.add_argument("--registry", default="", help="Trial registry path.")
    parser.add_argument("--pbo-splits", type=int, default=0, help="Override the configured splits.")
    return parser.parse_args()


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


async def run(args: argparse.Namespace) -> int:
    config = ConfigManager()
    registry_path = Path(
        args.registry
        if args.registry
        else str(config.get("trial_registry_path", "runs/trial_registry.db"))
    )
    splits = args.pbo_splits or int(config.get("pbo_splits", 8))
    confidence = float(config.get("dsr_min_confidence", 0.95))
    registry = TrialRegistry(registry_path)
    rows = await registry.trials(args.study)
    if not rows:
        print(f"study {args.study} has no recorded trials")
        return 1
    sharpes = [float(row["sharpe"]) for row in rows]
    best = max(rows, key=lambda row: float(row["sharpe"]))
    best_returns = [float(value) for value in best["returns"]]
    observations = int(best["n_obs"]) or len(best_returns)
    benchmark = expected_max_sharpe(len(rows), _variance(sharpes))
    deflated = deflated_sharpe(
        float(best["sharpe"]),
        observations,
        skewness(best_returns),
        kurtosis(best_returns),
        benchmark,
    )
    pbo = _pbo(rows, splits)
    print(f"study: {args.study}")
    print(f"trials: {len(rows)}")
    print(f"best sharpe: {float(best['sharpe']):.6f}")
    print(f"sharpe variance: {_variance(sharpes):.6f}")
    print(f"expected max sharpe: {benchmark:.6f}")
    print(f"deflated sharpe: {deflated:.6f}")
    print(f"deflated sharpe confidence: {confidence}")
    print(f"deflated sharpe passes: {deflated >= confidence}")
    print(f"pbo: {'n/a' if pbo is None else f'{pbo:.6f}'}")
    print(f"best params: {json.dumps(best['params'], sort_keys=True)}")
    return 0


def main() -> int:
    args = _parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
