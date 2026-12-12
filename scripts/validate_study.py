import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backtesting.trial_registry import TrialRegistry
from config.settings import ConfigManager
from domain.validation_stats import study_statistics


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Report the validation statistics of a study.")
    parser.add_argument("--study", required=True, help="Study identifier.")
    parser.add_argument("--registry", default="", help="Trial registry path.")
    parser.add_argument("--pbo-splits", type=int, default=0, help="Override the configured splits.")
    return parser.parse_args()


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
    stats = study_statistics(rows, confidence, splits)
    best = next((row for row in rows if row["trial_id"] == stats["best_trial_id"]), None)
    best_sharpe = stats["best_sharpe"]
    deflated = stats["deflated_sharpe"]
    pbo = stats["pbo"]
    print(f"study: {args.study}")
    print(f"trials: {stats['trials_total']}")
    print(f"trials valid: {stats['trials_valid']}")
    print(f"best sharpe: {'n/a' if best_sharpe is None else f'{best_sharpe:.6f}'}")
    print(f"sharpe variance: {stats['sharpe_variance']:.6f}")
    print(f"expected max sharpe: {stats['expected_max_sharpe']:.6f}")
    print(f"deflated sharpe: {'n/a' if deflated is None else f'{deflated:.6f}'}")
    print(f"deflated sharpe confidence: {confidence}")
    print(f"deflated sharpe passes: {stats['dsr_passes']}")
    print(f"pbo: {'n/a' if pbo is None else f'{pbo:.6f}'}")
    print(f"pbo reason: {stats['pbo_reason']}")
    print(f"best params: {json.dumps((best or {}).get('params', {}), sort_keys=True)}")
    return 0


def main() -> int:
    args = _parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
