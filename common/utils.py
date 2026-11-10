import asyncio
import random
import time
from collections.abc import Callable, Coroutine
from functools import wraps
from typing import Any

import numpy as np
import pandas as pd
import talib

from common.core import MarketAnalysis, SignalType
from config.logger import logger


class RateLimiter:
    def __init__(
        self,
        max_requests: int,
        time_window: int,
        scope: str = "endpoint",
        provider: str = "default",
    ):
        if scope not in ("endpoint", "provider"):
            raise ValueError(f"scope must be 'endpoint' or 'provider', got {scope!r}")
        self.max_requests = max_requests
        self.time_window = time_window
        self.scope = scope
        self.provider = provider
        self.requests: dict[str, list] = {}
        self.throttle_count = 0
        self.cooldown_count = 0
        self._cooldown_until = 0.0
        self._last_wait_log: dict[tuple[str, str], float] = {}
        self._lock = asyncio.Lock()

    def _bucket(self, endpoint: str) -> str:
        return "" if self.scope == "provider" else endpoint

    def _log_wait(self, bucket: str, reason: str, sleep_time: float) -> None:
        now = time.time()
        log_key = (bucket, reason)
        if now - self._last_wait_log.get(log_key, 0.0) < self.time_window:
            return
        self._last_wait_log[log_key] = now
        logger.debug(
            f"Rate limit {reason} for {bucket or self.provider}; waiting up to "
            f"{sleep_time:.2f}s ({self.throttle_count} throttle events so far)"
        )

    async def wait_if_needed(self, endpoint: str):
        bucket = self._bucket(endpoint)
        while True:
            throttled = False
            async with self._lock:
                now = time.time()

                if now < self._cooldown_until:
                    sleep_time = self._cooldown_until - now
                else:
                    reqs = [t for t in self.requests.get(bucket, []) if now - t < self.time_window]
                    self.requests[bucket] = reqs

                    if len(reqs) < self.max_requests:
                        reqs.append(now)
                        return

                    sleep_time = self.time_window - (now - reqs[0])
                    throttled = True

            if sleep_time <= 0:
                continue

            if throttled:
                self.throttle_count += 1
                self._log_wait(bucket, "hit", sleep_time)
            else:
                self._log_wait(bucket, "cooldown", sleep_time)
            await asyncio.sleep(sleep_time)

    async def penalize(self, seconds: float) -> None:
        async with self._lock:
            self.cooldown_count += 1
            deadline = time.time() + max(0.0, float(seconds))
            if deadline > self._cooldown_until:
                self._cooldown_until = deadline

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        return {
            "provider": self.provider,
            "scope": self.scope,
            "max_requests": self.max_requests,
            "time_window": self.time_window,
            "requests_in_window": sum(
                1 for bucket in self.requests.values() for t in bucket if now - t < self.time_window
            ),
            "throttle_count": self.throttle_count,
            "cooldown_count": self.cooldown_count,
            "cooldown_remaining": max(0.0, self._cooldown_until - now),
        }


class IndicatorNormalizer:
    def __init__(self):
        self.expected_ranges = {
            "rsi": (0, 100),
            "macd": (-10, 10),
            "stoch": (0, 100),
            "cci": (-300, 300),
            "williams_r": (-100, 0),
            "mfi": (0, 100),
            "bb": (0, 3),
            "atr": (0, 100),
            "adx": (0, 100),
            "volume": (0, float("inf")),
            "cmf": (-1, 1),
            "obv": (-float("inf"), float("inf")),
            "vwap": (0, float("inf")),
            "aroon": (0, 100),
            "uo": (0, 100),
            "roc": (-50, 50),
            "ad_line": (-float("inf"), float("inf")),
            "force_index": (-float("inf"), float("inf")),
            "vwma": (0, float("inf")),
            "keltner": (0, float("inf")),
            "donchian": (0, float("inf")),
            "trix": (-1, 1),
            "eom": (-0.5, 0.5),
            "std_dev": (0, 10),
            "stochrsi": (0, 100),
            "kst": (-50, 50),
            "mass": (10, 40),
            "corr_coef": (-1, 1),
            "elder_ray": (-10, 10),
            "momentum": (-50, 50),
            "dpo": (-20, 20),
            "choppiness": (0, 100),
            "vortex": (0, 2),
            "awesome": (-10, 10),
            "cmo": (-100, 100),
            "rvi": (-1, 1),
            "pvr": (0, 100),
            "ado": (-float("inf"), float("inf")),
            "pvt": (-float("inf"), float("inf")),
            "bop": (-1, 1),
            "linreg": (0, float("inf")),
            "linreg_slope": (-10, 10),
            "median_price": (0, float("inf")),
            "typical_price": (0, float("inf")),
            "weighted_close": (0, float("inf")),
            "hma": (0, float("inf")),
            "zlema": (0, float("inf")),
            "kama": (0, float("inf")),
            "t3": (0, float("inf")),
            "dema": (0, float("inf")),
            "tema": (0, float("inf")),
            "fisher": (-3, 3),
            "stc": (0, 100),
            "qqe": (0, 100),
            "connors_rsi": (0, 100),
            "smi": (-100, 100),
            "tsi": (-100, 100),
            "gann_hilo": (0, float("inf")),
            "ma_ribbon": (0, 100),
            "fractal": (0, float("inf")),
            "chaikin_vol": (-10, 10),
            "historical_vol": (0, 100),
            "ulcer_index": (0, 50),
            "atr_bands": (0, float("inf")),
            "bbw": (0, 1),
            "volume_osc": (-50, 50),
            "kvo": (-float("inf"), float("inf")),
            "frama": (0, float("inf")),
            "vidya": (0, float("inf")),
            "mama": (0, float("inf")),
            "rmi": (0, 100),
            "rsi2": (0, 100),
            "ppo": (-10, 10),
            "pvo": (-50, 50),
            "nvi": (0, float("inf")),
            "pvi": (0, float("inf")),
            "mfi_bw": (0, float("inf")),
            "ht_dc": (0, 100),
            "ht_trend_mode": (0, 1),
            "er": (0, 1),
            "coppock": (-20, 20),
            "bop_rsi": (0, 100),
            "price_action": (0, 100),
            "market_structure": (0, 100),
            "liquidity_levels": (0, float("inf")),
            "vw_rsi": (0, 100),
            "smc": (0, 100),
            "wyckoff_vsa": (0, 100),
            "adi": (0, float("inf")),
            "tii": (0, 100),
            "order_flow": (-100, 100),
        }

    def normalize_indicator(self, indicator_result, indicator_name: str):
        if (
            not hasattr(indicator_result, "value")
            or indicator_result.value is None
            or pd.isna(indicator_result.value)
        ):
            return indicator_result

        expected_min, expected_max = self.expected_ranges.get(indicator_name.lower(), (-1, 1))

        if expected_max == float("inf") and expected_min == -float("inf"):
            return indicator_result
        elif expected_max == float("inf"):
            if indicator_result.value > expected_min:
                normalized_value = min(
                    (
                        (indicator_result.value - expected_min) / (expected_min + 1e-6)
                        if (expected_min + 1e-6) != 0
                        else 0
                    ),
                    1.0,
                )
            else:
                normalized_value = -1.0
        elif expected_min == -float("inf"):
            if indicator_result.value < expected_max:
                normalized_value = max(
                    (
                        (indicator_result.value - expected_max) / abs(expected_max + 1e-6)
                        if (expected_max + 1e-6) != 0
                        else 0
                    ),
                    -1.0,
                )
            else:
                normalized_value = 1.0
        else:
            if expected_max > expected_min:
                normalized_value = (
                    2 * (indicator_result.value - expected_min) / (expected_max - expected_min) - 1
                )
                normalized_value = np.clip(normalized_value, -1.0, 1.0)
            else:
                normalized_value = 0.0

        normalized_result = type(indicator_result)(
            name=indicator_result.name,
            value=float(normalized_value),
            signal_strength=indicator_result.signal_strength,
            interpretation=indicator_result.interpretation,
        )

        return normalized_result


def async_retry(
    attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    jitter: float = 0.5,
    exceptions: tuple[type[Exception], ...] = (Exception,),
    ignore_exceptions: tuple[type[Exception], ...] = (),
):
    def decorator(
        func: Callable[..., Coroutine[Any, Any, Any]],
    ) -> Callable[..., Coroutine[Any, Any, Any]]:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            current_delay = delay
            for attempt in range(attempts):
                try:
                    return await func(*args, **kwargs)
                except ignore_exceptions as e:
                    raise e
                except exceptions as e:
                    last_exception = e
                    if attempt + 1 == attempts:
                        break
                    actual_delay = current_delay + random.uniform(0, jitter * current_delay)
                    logger.warning(
                        f"Attempt {attempt + 1}/{attempts} for {func.__name__} failed: {e}. "
                        f"Retrying in {actual_delay:.2f}s..."
                    )
                    await asyncio.sleep(actual_delay)
                    current_delay *= backoff
            logger.error(f"Function {func.__name__} failed after {attempts} attempts.")
            if last_exception:
                raise last_exception
            raise RuntimeError(f"Function {func.__name__} failed without a clear exception.")

        return wrapper

    return decorator


def get_support_resistance_strength(data: pd.DataFrame, level: float) -> float:
    if data.empty or "high" not in data.columns or "low" not in data.columns or level is None:
        return 0.0

    price_range = data["high"].max() - data["low"].min()
    if price_range == 0:
        return 1.0

    tolerance = price_range * 0.01

    touches = data[
        (abs(data["high"] - level) <= tolerance)
        | (abs(data["low"] - level) <= tolerance)
        | ((data["low"] <= level) & (data["high"] >= level))
    ]

    if touches.empty:
        return 0.0

    touch_count = len(touches)
    touch_score = np.log1p(touch_count) * 2.0

    volume_score = 1.0
    if "volume" in touches.columns and not touches["volume"].empty and touches["volume"].mean() > 0:
        avg_volume_at_touch = touches["volume"].mean()
        avg_volume_total = data["volume"].mean()
        if avg_volume_total > 0:
            volume_ratio = avg_volume_at_touch / avg_volume_total
            volume_score = np.clip(volume_ratio, 0.5, 2.0)

    recency_score = 0.5
    if isinstance(data.index, pd.DatetimeIndex) and not touches.empty:
        time_span = (data.index.max() - data.index.min()).total_seconds()
        if time_span > 0:
            last_touch = touches.index.max()
            days_since_touch = (data.index.max() - last_touch).total_seconds() / 86400
            recency_score = np.exp(-days_since_touch / 30)

    bounce_score = 0.0
    for idx in touches.index:
        pos = data.index.get_loc(idx)
        if pos < len(data) - 5:
            future_data = data.iloc[pos : pos + 5]
            if level < data.loc[idx, "close"]:
                bounce = (future_data["close"].max() - level) / price_range
            else:
                bounce = (level - future_data["close"].min()) / price_range
            bounce_score += np.clip(bounce, 0, 0.1)

    bounce_score = bounce_score / max(len(touches), 1) * 10

    strength = touch_score * 0.35 + volume_score * 0.25 + recency_score * 0.25 + bounce_score * 0.15

    return np.clip(strength, 0, 10)


def calculate_fibonacci_levels(data: pd.DataFrame, lookback: int = 100) -> dict[str, float]:
    if len(data) < lookback:
        lookback = len(data)

    recent_data = data.tail(lookback)
    highest_high = recent_data["high"].max()
    lowest_low = recent_data["low"].min()
    diff = highest_high - lowest_low

    if data["close"].iloc[-1] > data.iloc[-lookback]["close"]:
        levels = {
            "fib_0": highest_high,
            "fib_236": highest_high - (diff * 0.236),
            "fib_382": highest_high - (diff * 0.382),
            "fib_500": highest_high - (diff * 0.500),
            "fib_618": highest_high - (diff * 0.618),
            "fib_786": highest_high - (diff * 0.786),
            "fib_100": lowest_low,
            "fib_1272": highest_high + (diff * 0.272),
            "fib_1618": highest_high + (diff * 0.618),
        }
    else:
        levels = {
            "fib_0": lowest_low,
            "fib_236": lowest_low + (diff * 0.236),
            "fib_382": lowest_low + (diff * 0.382),
            "fib_500": lowest_low + (diff * 0.500),
            "fib_618": lowest_low + (diff * 0.618),
            "fib_786": lowest_low + (diff * 0.786),
            "fib_100": highest_high,
            "fib_1272": lowest_low - (diff * 0.272),
            "fib_1618": lowest_low - (diff * 0.618),
        }

    return levels


def calculate_pivot_points(data: pd.DataFrame) -> dict[str, float]:
    if len(data) < 1:
        return {}

    last_candle = data.iloc[-1]
    high = last_candle["high"]
    low = last_candle["low"]
    close = last_candle["close"]

    pivot = (high + low + close) / 3
    r1 = 2 * pivot - low
    s1 = 2 * pivot - high
    r2 = pivot + (high - low)
    s2 = pivot - (high - low)
    r3 = high + 2 * (pivot - low)
    s3 = low - 2 * (high - pivot)

    woody_pivot = (high + low + 2 * close) / 4
    woody_r1 = 2 * woody_pivot - low
    woody_s1 = 2 * woody_pivot - high

    diff = high - low
    camarilla_r4 = close + diff * 1.1 / 2
    camarilla_r3 = close + diff * 1.1 / 4
    camarilla_r2 = close + diff * 1.1 / 6
    camarilla_r1 = close + diff * 1.1 / 12
    camarilla_s1 = close - diff * 1.1 / 12
    camarilla_s2 = close - diff * 1.1 / 6
    camarilla_s3 = close - diff * 1.1 / 4
    camarilla_s4 = close - diff * 1.1 / 2

    return {
        "pivot": pivot,
        "r1": r1,
        "s1": s1,
        "r2": r2,
        "s2": s2,
        "r3": r3,
        "s3": s3,
        "woody_pivot": woody_pivot,
        "woody_r1": woody_r1,
        "woody_s1": woody_s1,
        "cam_r4": camarilla_r4,
        "cam_r3": camarilla_r3,
        "cam_r2": camarilla_r2,
        "cam_r1": camarilla_r1,
        "cam_s1": camarilla_s1,
        "cam_s2": camarilla_s2,
        "cam_s3": camarilla_s3,
        "cam_s4": camarilla_s4,
    }


def calculate_dynamic_levels(
    data: pd.DataFrame,
    signal_type: SignalType,
    market_context: MarketAnalysis,
    order_book=None,
    stop_atr_multiplier_base: float = 1.2,
    stop_atr_multiplier_high_adx: float = 1.5,
    stop_adx_threshold: float = 40.0,
    target_min_rr_base: float = 1.8,
    target_min_rr_high_adx: float = 2.0,
    target_adx_threshold: float = 35.0,
    stop_use_structure_levels: bool = True,
    target_use_structure_levels: bool = True,
    stop_mode: str = "atr",
    stop_percent: float = 2.0,
    target_percent: float = 4.0,
) -> dict[str, float]:
    last_close = data["close"].iloc[-1]

    adx_val = market_context.adx if hasattr(market_context, "adx") else 25

    volatility_multiplier = 1.0 + np.clip(market_context.volatility / 10, 0, 1)

    if market_context.volatility > 0:
        atr = (market_context.volatility / 100 * last_close) * volatility_multiplier
    else:
        atr = data["close"].pct_change().std() * last_close

    if pd.isna(atr) or atr <= 0:
        atr = last_close * 0.02

    min_rr = target_min_rr_high_adx if adx_val > target_adx_threshold else target_min_rr_base

    entry = float(last_close)

    atr_multiplier = (
        stop_atr_multiplier_high_adx if adx_val > stop_adx_threshold else stop_atr_multiplier_base
    )
    risk = atr * atr_multiplier

    if signal_type == SignalType.BUY:
        base_stop_loss = entry - risk
        base_take_profit = entry + (risk * min_rr)
    else:
        base_stop_loss = entry + risk
        base_take_profit = entry - (risk * min_rr)

    if signal_type == SignalType.BUY:
        valid_supports = [
            s
            for s in market_context.support_levels
            if isinstance(s, (int, float)) and s < entry and s > base_stop_loss - risk
        ]
        if stop_use_structure_levels and valid_supports:
            stop_loss = max(valid_supports)
        else:
            stop_loss = base_stop_loss

        valid_resistances = [
            r
            for r in market_context.resistance_levels
            if isinstance(r, (int, float)) and r > entry and r < base_take_profit + risk
        ]
        if target_use_structure_levels and valid_resistances:
            take_profit = min(valid_resistances)
        else:
            take_profit = base_take_profit

    else:
        valid_resistances = [
            r
            for r in market_context.resistance_levels
            if isinstance(r, (int, float)) and r > entry and r < base_stop_loss + risk
        ]
        if stop_use_structure_levels and valid_resistances:
            stop_loss = min(valid_resistances)
        else:
            stop_loss = base_stop_loss

        valid_supports = [
            s
            for s in market_context.support_levels
            if isinstance(s, (int, float)) and s < entry and s > base_take_profit - risk
        ]
        if target_use_structure_levels and valid_supports:
            take_profit = max(valid_supports)
        else:
            take_profit = base_take_profit

    if order_book and hasattr(order_book, "bids") and signal_type == SignalType.BUY:
        major_bid = max([p for p, _ in order_book.bids[:5]]) if order_book.bids else None
        if major_bid and abs(major_bid - stop_loss) / stop_loss < 0.005:
            stop_loss = major_bid * 0.995

    trailing_stop_distance = atr * 0.8
    breakeven_distance = abs(entry - stop_loss) * 0.5

    if stop_mode == "percent":
        if signal_type == SignalType.BUY:
            stop_loss = entry * (1 - stop_percent / 100)
            take_profit = entry * (1 + target_percent / 100)
        else:
            stop_loss = entry * (1 + stop_percent / 100)
            take_profit = entry * (1 - target_percent / 100)

    return {
        "primary_entry": entry,
        "secondary_entry": entry,
        "primary_exit": take_profit,
        "secondary_exit": take_profit,
        "tight_stop": stop_loss,
        "wide_stop": stop_loss,
        "breakeven_point": (
            entry + breakeven_distance
            if signal_type == SignalType.BUY
            else entry - breakeven_distance
        ),
        "trailing_stop": trailing_stop_distance,
    }


def calculate_risk_reward_ratio(
    entry_price: float, stop_loss: float, take_profit: float, signal_type: SignalType
) -> float:
    if signal_type not in [SignalType.BUY, SignalType.SELL]:
        return 0.0

    risk = abs(entry_price - stop_loss)
    reward = abs(take_profit - entry_price)

    if risk == 0:
        return 999.0

    commission_per_trade = 0.001
    slippage = 0.0005

    effective_risk = risk + (entry_price * (commission_per_trade + slippage))
    effective_reward = reward - (entry_price * (commission_per_trade + slippage))

    return effective_reward / effective_risk if effective_risk > 0 else 0.0


def validate_signal_timing(
    data: pd.DataFrame, signal_type, min_candles_from_extreme: int = 3
) -> tuple[bool, str]:
    if len(data) < min_candles_from_extreme + 5:
        return True, "Not enough data for validation"

    recent_data = data.tail(min_candles_from_extreme + 5)
    current_price = data["close"].iloc[-1]

    highest_high = recent_data["high"].max()
    lowest_low = recent_data["low"].min()
    price_range = highest_high - lowest_low

    if price_range == 0:
        return True, "Invalid price range"

    if signal_type == SignalType.BUY:
        distance_from_high = (highest_high - current_price) / price_range
        if distance_from_high < 0.1:
            return False, "Too close to recent high for BUY signal"

        lowest_index = recent_data["low"].idxmin()
        candles_since_low = len(recent_data) - recent_data.index.get_loc(lowest_index) - 1

        if candles_since_low < min_candles_from_extreme:
            return False, f"Too soon after recent low ({candles_since_low} candles)"

    else:
        distance_from_low = (current_price - lowest_low) / price_range
        if distance_from_low < 0.1:
            return False, "Too close to recent low for SELL signal"

        highest_index = recent_data["high"].idxmax()
        candles_since_high = len(recent_data) - recent_data.index.get_loc(highest_index) - 1

        if candles_since_high < min_candles_from_extreme:
            return False, f"Too soon after recent high ({candles_since_high} candles)"

    last_candle = data.iloc[-1]
    body_size = abs(last_candle["close"] - last_candle["open"])
    total_size = last_candle["high"] - last_candle["low"]

    if total_size > 0:
        body_ratio = body_size / total_size
        if body_ratio < 0.3:
            return False, "Current candle has very long shadows (potential reversal)"

    return True, "Signal timing validated"


def detect_market_regime(data: pd.DataFrame, lookback: int = 50) -> dict[str, Any]:
    if len(data) < lookback:
        lookback = len(data)

    recent_data = data.tail(lookback)

    try:
        adx = talib.ADX(
            recent_data["high"].to_numpy(),
            recent_data["low"].to_numpy(),
            recent_data["close"].to_numpy(),
            timeperiod=14,
        )
        current_adx = adx[-1] if len(adx) > 0 and not pd.isna(adx[-1]) else 20
    except Exception as e:
        logger.opt(exception=True).debug(f"ADX fallback used: {e}")
        current_adx = 20

    if current_adx > 25:
        market_type = "trending"
    elif current_adx < 20:
        market_type = "ranging"
    else:
        market_type = "transitional"

    returns = recent_data["close"].pct_change()
    volatility = returns.std() * np.sqrt(252)

    if volatility > returns.std() * 1.5:
        volatility_regime = "high"
    elif volatility < returns.std() * 0.5:
        volatility_regime = "low"
    else:
        volatility_regime = "normal"

    hurst = None
    try:
        from analysis.market_analyzer import MarketConditionAnalyzer

        analyzer = MarketConditionAnalyzer()
        hurst = analyzer._calculate_hurst_exponent(recent_data["close"])

        if hurst:
            if hurst > 0.55:
                trend_persistence = "persistent"
            elif hurst < 0.45:
                trend_persistence = "mean_reverting"
            else:
                trend_persistence = "random_walk"
        else:
            trend_persistence = "unknown"
    except Exception as e:
        logger.opt(exception=True).debug(f"Hurst fallback used: {e}")
        trend_persistence = "unknown"
        hurst = None

    if market_type == "trending" and trend_persistence == "persistent":
        recommended_strategy = "trend_following"
    elif market_type == "ranging" and trend_persistence == "mean_reverting":
        recommended_strategy = "mean_reversion"
    elif volatility_regime == "high":
        recommended_strategy = "breakout"
    else:
        recommended_strategy = "balanced"

    return {
        "market_type": market_type,
        "adx": round(current_adx, 2),
        "volatility": round(volatility * 100, 2),
        "volatility_regime": volatility_regime,
        "trend_persistence": trend_persistence,
        "hurst_exponent": round(hurst, 3) if hurst else None,
        "recommended_strategy": recommended_strategy,
    }


def format_number(value: float, decimals: int = 2) -> str:
    return f"{value:,.{decimals}f}"


def calculate_correlation_matrix(symbols_data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    if not symbols_data:
        return pd.DataFrame()

    closes = pd.DataFrame({symbol: data["close"] for symbol, data in symbols_data.items()})

    returns = closes.pct_change().dropna()
    correlation_matrix = returns.corr()

    return correlation_matrix
