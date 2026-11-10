from collections.abc import Mapping
from typing import Any

RISK_RAISING_LIMITS: dict[str, float] = {
    "risk_per_trade_pct": 2.0,
    "max_leverage": 5.0,
    "max_portfolio_exposure_pct": 80.0,
    "max_single_position_pct": 15.0,
    "max_daily_loss_pct": 6.0,
    "max_concurrent_positions": 8,
    "kelly_fraction": 0.5,
}


def risk_raising_keys(changes: Mapping[str, Any]) -> list[str]:
    raising: list[str] = []
    for key, limit in RISK_RAISING_LIMITS.items():
        if key not in changes:
            continue
        value = changes[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if float(value) > float(limit):
            raising.append(key)
    return raising


def cross_field_warnings(values: Mapping[str, Any]) -> list[str]:
    from config.profile_schema import get_entry

    def _value(key: str) -> Any:
        if key in values:
            return values[key]
        entry = get_entry(key)
        return entry.default if entry is not None else None

    def _number(key: str) -> float | None:
        raw = _value(key)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        return float(raw)

    warnings: list[str] = []
    single = _number("max_single_position_pct")
    exposure = _number("max_portfolio_exposure_pct")
    if single is not None and exposure is not None and single > exposure:
        warnings.append("Max single position % is above max portfolio exposure %.")
    signal_rr = _number("signal_min_risk_reward_ratio")
    base_rr = _number("min_risk_reward")
    if signal_rr is not None and base_rr is not None and signal_rr < base_rr:
        warnings.append("Signal minimum risk reward is below the minimum risk reward.")
    daily = _number("max_daily_loss_pct")
    weekly = _number("max_weekly_loss_pct")
    if daily is not None and weekly is not None and daily > weekly:
        warnings.append("Max daily loss % is above max weekly loss %.")
    drawdown = _number("max_drawdown_pct")
    if weekly is not None and drawdown is not None and weekly > drawdown:
        warnings.append("Max weekly loss % is above max drawdown %.")
    if bool(_value("quiet_hours_enabled")) and _value("quiet_hours_start") == _value(
        "quiet_hours_end"
    ):
        warnings.append("Quiet hours start and end are the same.")
    if str(_value("stop_mode")) == "percent":
        stop_percent = _number("stop_percent")
        target_percent = _number("target_percent")
        if (
            stop_percent is not None
            and target_percent is not None
            and base_rr is not None
            and target_percent < base_rr * stop_percent
        ):
            warnings.append(
                "Profit target % gives a risk reward below the minimum risk reward."
            )
    return warnings
