import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from config.settings import ConfigManager
from domain.regime_hmm import calibrate_state_multipliers
from modeling.artifacts import ArtifactRegistry, build_metadata
from strategy.regime_model import REGIME_MODEL_TYPE, SIDECAR_FILE, RegimeService, build_observations
from trading.ledger import PaperLedger

PARAMS: dict[str, Any] = {
    "model": "gaussian-hmm",
    "diagonal_covariance": True,
    "scaled_forward_backward": True,
}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train the regime HMM on recent candles.")
    parser.add_argument("--symbol", default="", help="Train one symbol instead of the universe.")
    parser.add_argument("--timeframe", default="", help="Timeframe to train on.")
    parser.add_argument("--bars", type=int, default=400, help="Number of recent bars to use.")
    parser.add_argument("--version", default="", help="Explicit artifact version name.")
    return parser.parse_args()


async def _fetch_candles(provider, symbol: str, timeframe: str, bars: int) -> pd.DataFrame | None:
    try:
        frame = await provider.fetch_ohlcv_data(symbol, timeframe, limit=bars)
    except Exception as exc:
        print(f"fetch failed for {symbol}-{timeframe}: {exc}")
        return None
    if frame is None or frame.empty:
        return None
    return frame


def _state_stats(ledger_rows: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    stats: dict[str, tuple[int, int]] = {}
    for row in ledger_rows:
        if str(row.get("hmm_state_source", "")) != "entry":
            continue
        state = row.get("hmm_state")
        if not state:
            continue
        wins, total = stats.get(str(state), (0, 0))
        if str(row.get("exit_reason")) == "target":
            wins += 1
        stats[str(state)] = (wins, total + 1)
    return stats


def _payload(parameters, log_likelihood: float, threshold: float) -> dict[str, Any]:
    return {
        "means": [list(row) for row in parameters.means],
        "variances": [list(row) for row in parameters.variances],
        "transitions": [list(row) for row in parameters.transitions],
        "initial": list(parameters.initial),
        "log_likelihood_threshold": threshold,
        "state_names": list(parameters.state_names),
        "observation_mean": list(parameters.observation_mean),
        "observation_deviation": list(parameters.observation_deviation),
        "log_likelihood": log_likelihood,
    }


async def run(args: argparse.Namespace) -> int:
    config = ConfigManager()
    service = RegimeService(config)
    registry = ArtifactRegistry()
    ledger = PaperLedger()
    resolutions = await ledger.load_labeled_resolutions()
    state_stats = _state_stats(resolutions)
    overall_wins = sum(1 for row in resolutions if str(row.get("exit_reason")) == "target")
    overall_rate = overall_wins / len(resolutions) if resolutions else 0.0

    from data.data_provider import MarketDataProvider

    provider = MarketDataProvider()
    await provider.initialize()
    symbols = [args.symbol] if args.symbol else list(config.get("symbols", []))
    timeframe = args.timeframe or "1d"
    trained = 0
    try:
        for symbol in symbols:
            frame = await _fetch_candles(provider, symbol, timeframe, args.bars)
            if frame is None:
                print(f"skip {symbol}-{timeframe}: no candles")
                continue
            observations = build_observations(frame)
            if len(observations) < service.states:
                print(
                    f"skip {symbol}-{timeframe}: {len(observations)} observations "
                    f"below {service.states} states"
                )
                continue
            try:
                parameters, log_likelihood, threshold = service.fit(frame)
            except ValueError as exc:
                print(f"skip {symbol}-{timeframe}: {exc}")
                continue
            multipliers: dict[str, float] = {}
            if overall_rate > 0.0 and state_stats:
                multipliers = calibrate_state_multipliers(
                    state_stats,
                    overall_rate,
                    service.min_samples,
                    service.multiplier_min,
                    service.multiplier_max,
                )
            oos: dict[str, Any] = {
                "log_likelihood": log_likelihood,
                "unknown_threshold": threshold,
                "state_names": list(parameters.state_names),
                "observations": len(observations),
                "state_multipliers": multipliers,
            }
            with tempfile.TemporaryDirectory(prefix="regime-hmm-") as staging_name:
                staging = Path(staging_name)
                sidecar = staging / SIDECAR_FILE
                sidecar.write_text(
                    json.dumps(_payload(parameters, log_likelihood, threshold), indent=2),
                    encoding="utf-8",
                )
                index = pd.DatetimeIndex(
                    pd.to_datetime(list(frame.index[-len(observations) :]), utc=True)
                )
                metadata = build_metadata(
                    pd.DataFrame({"observation": range(len(index))}, index=index),
                    list(parameters.state_names),
                    PARAMS,
                    oos,
                    source_files=[sidecar],
                )
                registry.create_version(
                    REGIME_MODEL_TYPE,
                    symbol,
                    timeframe,
                    [sidecar],
                    metadata=metadata,
                    version=args.version or None,
                )
            trained += 1
            print(
                f"trained {symbol}-{timeframe}: states={len(parameters.state_names)} "
                f"observations={len(observations)} ll={log_likelihood:.4f} "
                f"threshold={threshold:.4f} multipliers={multipliers}"
            )
    finally:
        await provider.close()

    if trained == 0:
        print("no regime artifact trained")
        return 1
    print(f"artifacts written: {trained}")
    return 0


def main() -> int:
    args = _parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
