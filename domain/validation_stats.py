import math
from collections.abc import Sequence
from itertools import combinations
from statistics import NormalDist
from typing import Any

EULER_MASCHERONI = 0.5772156649


def _mean(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("values must not be empty")
    return math.fsum(values) / len(values)


def _moment(values: Sequence[float], order: int) -> float:
    center = _mean(values)
    return math.fsum((value - center) ** order for value in values) / len(values)


def _finite(values: Sequence[float]) -> list[float]:
    result: list[float] = []
    for value in values:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("returns must be finite")
        result.append(number)
    return result


def sharpe(returns: Sequence[float]) -> float:
    values = _finite(returns)
    if len(values) < 2:
        return 0.0
    mean = _mean(values)
    variance = _moment(values, 2) * len(values) / (len(values) - 1)
    if variance <= 0.0:
        return 0.0
    value = mean / math.sqrt(variance)
    return value if math.isfinite(value) else 0.0


def skewness(returns: Sequence[float]) -> float:
    values = _finite(returns)
    if len(values) < 2:
        return 0.0
    second = _moment(values, 2)
    if second <= 0.0:
        return 0.0
    return float(_moment(values, 3) / second**1.5)


def kurtosis(returns: Sequence[float]) -> float:
    values = _finite(returns)
    if len(values) < 2:
        return 0.0
    second = _moment(values, 2)
    if second <= 0.0:
        return 0.0
    return _moment(values, 4) / second**2


def expected_max_sharpe(n_trials: float, variance_of_sharpes: float) -> float:
    trials = int(n_trials)
    if trials <= 1:
        return 0.0
    variance = float(variance_of_sharpes)
    if not math.isfinite(variance) or variance < 0.0:
        raise ValueError("variance_of_sharpes must be finite and non-negative")
    normal = NormalDist()
    first = (1.0 - EULER_MASCHERONI) * normal.inv_cdf(1.0 - 1.0 / trials)
    second = EULER_MASCHERONI * normal.inv_cdf(1.0 - 1.0 / (trials * math.e))
    value = math.sqrt(variance) * (first + second)
    return value if math.isfinite(value) else 0.0


def deflated_sharpe(
    sr: float,
    n_obs: int,
    skew: float,
    kurt: float,
    sr_benchmark: float,
) -> float:
    observed = float(sr)
    benchmark = float(sr_benchmark)
    if not math.isfinite(observed) or not math.isfinite(benchmark):
        raise ValueError("sharpe values must be finite")
    observations = int(n_obs)
    if observations < 2:
        return 0.0
    denominator = 1.0 - skew * observed + ((kurt - 1.0) / 4.0) * observed**2
    if denominator <= 0.0:
        return 0.0
    value = NormalDist().cdf(
        (observed - benchmark) * math.sqrt(observations - 1) / math.sqrt(denominator)
    )
    return min(1.0, max(0.0, value))


def _matrix(returns_matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    rows = [_finite(row) for row in returns_matrix]
    if not rows:
        raise ValueError("returns_matrix must not be empty")
    width = len(rows[0])
    if width == 0:
        raise ValueError("returns_matrix must have at least one configuration")
    for row in rows:
        if len(row) != width:
            raise ValueError("returns_matrix rows must have equal length")
    return rows


def _blocks(rows: list[list[float]], splits: int) -> list[list[int]]:
    base = len(rows) // splits
    if base < 1 or base * splits != len(rows):
        raise ValueError("returns_matrix length must divide evenly into splits")
    result: list[list[int]] = []
    for index in range(splits):
        start = index * base
        result.append(list(range(start, start + base)))
    return result


def _logit(rank: float, configurations: int) -> float:
    omega = min(1.0 - 1e-12, max(1e-12, rank / (configurations + 1.0)))
    return math.log(omega / (1.0 - omega))


def validation_gate_decision(
    stats: dict[str, Any] | None, max_pbo: float, min_dsr: float
) -> dict[str, Any]:
    values = stats or {}
    reasons: list[str] = []
    deflated = values.get("deflated_sharpe")
    if deflated is None:
        reasons.append("dsr_unavailable")
    elif float(deflated) < float(min_dsr):
        reasons.append("dsr_below_threshold")
    pbo = values.get("pbo")
    if pbo is None:
        reasons.append("pbo_unavailable")
    elif float(pbo) > float(max_pbo):
        reasons.append("pbo_above_threshold")
    return {"decision": "fail" if reasons else "pass", "reasons": tuple(reasons)}


def study_statistics(
    rows: Sequence[dict[str, Any]], dsr_min_confidence: float, pbo_splits: int
) -> dict[str, Any]:
    valid_kinds = {"walk_forward_oos", "cpcv_median_path"}
    valid = [row for row in rows if str(row.get("series_kind", "legacy")) in valid_kinds]
    valid_sharpes = [float(row.get("sharpe", 0.0)) for row in valid]
    if len(valid_sharpes) >= 2:
        mean = math.fsum(valid_sharpes) / len(valid_sharpes)
        variance = math.fsum((value - mean) ** 2 for value in valid_sharpes) / (
            len(valid_sharpes) - 1
        )
    else:
        variance = 0.0
    benchmark = expected_max_sharpe(len(valid), variance)
    best_sharpe = None
    best_trial_id = None
    n_obs_best = 0
    deflated = None
    dsr_passes = False
    if valid:
        best = max(valid, key=lambda row: float(row.get("sharpe", 0.0)))
        best_sharpe = float(best.get("sharpe", 0.0))
        best_trial_id = str(best.get("trial_id", ""))
        best_returns = [float(value) for value in (best.get("returns") or [])]
        n_obs_best = int(best.get("n_obs") or len(best_returns))
        deflated = deflated_sharpe(
            best_sharpe,
            n_obs_best,
            skewness(best_returns),
            kurtosis(best_returns),
            benchmark,
        )
        dsr_passes = deflated >= float(dsr_min_confidence)
    pbo = None
    if len(valid) < 2:
        pbo_reason = "too_few_trials"
    else:
        series_list = [[float(value) for value in (row.get("returns") or [])] for row in valid]
        lengths = {len(series) for series in series_list}
        if len(lengths) != 1:
            pbo_reason = "length_mismatch"
        else:
            length = lengths.pop()
            splits = int(pbo_splits)
            if splits < 4 or splits % 2 != 0 or splits > length:
                pbo_reason = "invalid_splits"
            elif length % splits != 0:
                pbo_reason = "length_mismatch"
            elif all(series == series_list[0] for series in series_list[1:]):
                pbo_reason = "identical_configurations"
            else:
                matrix = [[column[t] for column in series_list] for t in range(length)]
                try:
                    pbo = pbo_cscv(matrix, splits)
                    pbo_reason = "ok"
                except ValueError:
                    pbo = None
                    pbo_reason = "length_mismatch"
    return {
        "trials_total": len(rows),
        "trials_valid": len(valid),
        "best_sharpe": best_sharpe,
        "best_trial_id": best_trial_id,
        "n_obs_best": n_obs_best,
        "sharpe_variance": float(variance),
        "expected_max_sharpe": float(benchmark),
        "deflated_sharpe": deflated,
        "dsr_passes": dsr_passes,
        "pbo": pbo,
        "pbo_reason": pbo_reason,
    }


def pbo_cscv(returns_matrix: Sequence[Sequence[float]], splits: int) -> float:
    rows = _matrix(returns_matrix)
    groups = int(splits)
    if groups < 4 or groups % 2 != 0:
        raise ValueError("splits must be even and at least four")
    if groups > len(rows):
        raise ValueError("splits must not exceed the number of observations")
    blocks = _blocks(rows, groups)
    configurations = len(rows[0])
    if configurations < 2:
        raise ValueError("pbo_cscv needs at least two configurations")
    half = groups // 2
    failures = 0
    paths = 0
    for combo in combinations(range(groups), half):
        sample = set(combo)
        in_sample_rows = [row for block in combo for row in blocks[block]]
        out_of_sample_rows = [
            row for block in range(groups) if block not in sample for row in blocks[block]
        ]
        in_sample_sharpes = [
            sharpe([rows[row][configuration] for row in in_sample_rows])
            for configuration in range(configurations)
        ]
        out_of_sample_sharpes = [
            sharpe([rows[row][configuration] for row in out_of_sample_rows])
            for configuration in range(configurations)
        ]
        best = max(range(configurations), key=lambda index: in_sample_sharpes[index])
        target = out_of_sample_sharpes[best]
        below = sum(1 for value in out_of_sample_sharpes if value < target)
        tied = sum(
            1
            for configuration, value in enumerate(out_of_sample_sharpes)
            if configuration != best and value == target
        )
        rank = 1 + below + 0.5 * tied
        if _logit(rank, configurations) <= 0.0:
            failures += 1
        paths += 1
    if paths == 0:
        raise ValueError("no combinations were evaluated")
    return failures / paths
