import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

BUY_SIDE = "buy"
SELL_SIDE = "sell"


@dataclass(frozen=True)
class BookFill:
    filled: float
    avg_price: float
    slippage_fraction: float
    remaining: float


def _positive(value: float, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    if number <= 0.0:
        raise ValueError(f"{name} must be positive")
    return number


def _finite(value: float, name: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _levels(
    levels: Iterable[Sequence[float]], side: str
) -> list[tuple[float, float]]:
    normalized = str(side).lower()
    if normalized not in (BUY_SIDE, SELL_SIDE):
        raise ValueError("side must be buy or sell")
    result: list[tuple[float, float]] = []
    for level in levels:
        if level is None:
            continue
        price = float(level[0])
        size = float(level[1])
        if not math.isfinite(price) or not math.isfinite(size):
            raise ValueError("book levels must be finite")
        if price <= 0.0 or size < 0.0:
            raise ValueError("book levels must hold positive prices and non-negative sizes")
        result.append((price, size))
    return result


def walk_book(
    levels: Sequence[Sequence[float]],
    side: str,
    quantity: float,
) -> BookFill:
    normalized = str(side).lower()
    book = _levels(levels, normalized)
    target = _finite(quantity, "quantity")
    if not book or target <= 0.0:
        return BookFill(0.0, 0.0, 0.0, max(target, 0.0))
    if normalized == BUY_SIDE:
        best = min(price for price, _ in book)
        ordered = sorted(book, key=lambda item: item[0])
    else:
        best = max(price for price, _ in book)
        ordered = sorted(book, key=lambda item: item[0], reverse=True)
    remaining = target
    notional = 0.0
    filled = 0.0
    for price, size in ordered:
        if remaining <= 0.0:
            break
        take = min(size, remaining)
        if take <= 0.0:
            continue
        notional += price * take
        filled += take
        remaining -= take
    if filled <= 0.0:
        return BookFill(0.0, 0.0, 0.0, target)
    average = notional / filled
    if normalized == BUY_SIDE:
        slippage = (average - best) / best if best > 0.0 else 0.0
    else:
        slippage = (best - average) / best if best > 0.0 else 0.0
    return BookFill(filled, average, slippage, target - filled)


def square_root_impact(
    quantity: float,
    adv: float,
    daily_vol: float,
    k: float,
) -> float | None:
    size = _finite(quantity, "quantity")
    volume = _finite(adv, "adv")
    volatility = _finite(daily_vol, "daily_vol")
    coefficient = _finite(k, "k")
    if volume <= 0.0:
        return None
    if size < 0.0 or volatility < 0.0 or coefficient < 0.0:
        raise ValueError("quantity, daily_vol and k must be non-negative")
    value = coefficient * volatility * math.sqrt(size / volume)
    if not math.isfinite(value):
        raise ValueError("impact estimate is not finite")
    return value


def funding_payment(
    notional: float,
    side: str,
    rate_per_period: float,
    held_hours: float,
    period_hours: float,
) -> float:
    size = _finite(notional, "notional")
    normalized = str(side).lower()
    if normalized not in (BUY_SIDE, SELL_SIDE):
        raise ValueError("side must be buy or sell")
    rate = _finite(rate_per_period, "rate_per_period")
    held = _finite(held_hours, "held_hours")
    period = _positive(period_hours, "period_hours")
    if held < 0.0:
        raise ValueError("held_hours must be non-negative")
    periods = math.floor(held / period)
    sign = 1.0 if normalized == BUY_SIDE else -1.0
    return periods * rate * size * sign


def calibrate_impact_k(observations: Iterable[Mapping[str, float]]) -> float:
    numerator = 0.0
    denominator = 0.0
    seen = 0
    for item in observations:
        if item is None:
            continue
        predicted = float(item.get("predicted_base", 0.0))
        realized = float(item.get("realized_fraction", 0.0))
        if not math.isfinite(predicted) or not math.isfinite(realized):
            raise ValueError("impact observations must be finite")
        numerator += predicted * realized
        denominator += predicted * predicted
        seen += 1
    if seen == 0 or denominator <= 0.0:
        return 1.0
    value = numerator / denominator
    if not math.isfinite(value):
        raise ValueError("impact calibration is not finite")
    return min(5.0, max(0.05, value))
