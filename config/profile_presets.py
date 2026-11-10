from collections.abc import Mapping
from typing import Any

RISK_PRESETS: dict[str, dict[str, Any]] = {
    "conservative": {
        "risk_per_trade_pct": 0.5,
        "max_portfolio_exposure_pct": 30.0,
        "max_single_position_pct": 5.0,
        "max_concurrent_positions": 3,
        "max_daily_loss_pct": 2.0,
        "max_weekly_loss_pct": 5.0,
        "max_drawdown_pct": 10.0,
        "max_leverage": 1.0,
        "min_risk_reward": 2.5,
        "volatility_target_pct": 1.5,
        "kelly_fraction": 0.25,
        "loss_streak_threshold": 2,
        "loss_streak_size_multiplier": 0.5,
        "weekly_loss_reduction_ratio": 0.5,
    },
    "balanced": {
        "risk_per_trade_pct": 1.0,
        "max_portfolio_exposure_pct": 60.0,
        "max_single_position_pct": 10.0,
        "max_concurrent_positions": 6,
        "max_daily_loss_pct": 4.0,
        "max_weekly_loss_pct": 10.0,
        "max_drawdown_pct": 20.0,
        "max_leverage": 3.0,
        "min_risk_reward": 2.0,
        "volatility_target_pct": 2.0,
        "kelly_fraction": 0.5,
        "loss_streak_threshold": 3,
        "loss_streak_size_multiplier": 0.5,
        "weekly_loss_reduction_ratio": 0.5,
    },
    "aggressive": {
        "risk_per_trade_pct": 2.0,
        "max_portfolio_exposure_pct": 80.0,
        "max_single_position_pct": 15.0,
        "max_concurrent_positions": 8,
        "max_daily_loss_pct": 6.0,
        "max_weekly_loss_pct": 12.0,
        "max_drawdown_pct": 25.0,
        "max_leverage": 5.0,
        "min_risk_reward": 2.0,
        "volatility_target_pct": 3.0,
        "kelly_fraction": 0.5,
        "loss_streak_threshold": 4,
        "loss_streak_size_multiplier": 0.5,
        "weekly_loss_reduction_ratio": 0.5,
    },
}

STRICTNESS_PRESETS: dict[str, dict[str, Any]] = {
    "relaxed": {
        "min_confidence_by_timeframe": {"1h": 77, "4h": 73, "1d": 67, "1w": 63, "1M": 60},
        "signal_min_risk_reward_ratio": 2.0,
    },
    "standard": {
        "min_confidence_by_timeframe": {"1h": 82, "4h": 78, "1d": 72, "1w": 68, "1M": 65},
        "signal_min_risk_reward_ratio": 2.8,
    },
    "strict": {
        "min_confidence_by_timeframe": {"1h": 87, "4h": 83, "1d": 77, "1w": 73, "1M": 70},
        "signal_min_risk_reward_ratio": 3.2,
    },
}


def detect_preset(values: Mapping[str, Any], presets: dict[str, dict[str, Any]]) -> str:
    for name, preset in presets.items():
        matched = True
        for key, expected in preset.items():
            if values.get(key) != expected:
                matched = False
                break
        if matched:
            return name
    return "custom"
