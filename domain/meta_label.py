import math
from collections.abc import Sequence
from dataclasses import dataclass

TARGET_REASON = "target"
STOP_REASON = "stop"
DIRECTION_FEATURE = "__direction"
TIMEFRAME_FEATURE = "__timeframe"
CONFIDENCE_FEATURE = "__confidence"
AUX_FEATURES = (DIRECTION_FEATURE, TIMEFRAME_FEATURE, CONFIDENCE_FEATURE)


@dataclass(frozen=True)
class MetaLabelRow:
    symbol: str
    timeframe: str
    candle_time: str
    confidence: float
    direction: str
    label: int
    values: dict[str, float]


@dataclass(frozen=True)
class ReliabilityBin:
    index: int
    count: int
    mean_prediction: float
    observed_rate: float


@dataclass(frozen=True)
class Calibrator:
    kind: str
    points: tuple[tuple[float, float], ...] = ()
    slope: float = 1.0
    intercept: float = 0.0


def label_from_reason(reason: str) -> int | None:
    if reason == TARGET_REASON:
        return 1
    if reason == STOP_REASON:
        return 0
    return None


def split_counts(total: int) -> tuple[int, int, int]:
    if total <= 0:
        return 0, 0, 0
    train = int(total * 0.7)
    calibration = int(total * 0.15)
    evaluation = total - train - calibration
    if evaluation < 0:
        evaluation = 0
    if train == 0 and total >= 2:
        train = 1
        calibration = int((total - train) * 0.15)
        evaluation = total - train - calibration
    return max(train, 0), max(calibration, 0), max(evaluation, 0)


def _checked(values: Sequence[float], name: str) -> list[float]:
    result: list[float] = []
    for value in values:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{name} contains a non-finite value")
        result.append(number)
    return result


def isotonic_calibrate(scores: Sequence[float], labels: Sequence[int]) -> Calibrator:
    if len(scores) != len(labels):
        raise ValueError("scores and labels must have the same length")
    if not scores:
        return Calibrator(kind="isotonic")
    checked = _checked(scores, "scores")
    order = sorted(range(len(checked)), key=lambda index: checked[index])
    blocks: list[dict[str, float]] = []
    for index in order:
        score = checked[index]
        target = float(labels[index])
        blocks.append({"sum": target, "count": 1.0, "x": score})
        while len(blocks) > 1:
            previous = blocks[-2]
            current = blocks[-1]
            if previous["sum"] / previous["count"] <= current["sum"] / current["count"] + 1e-12:
                break
            previous["sum"] += current["sum"]
            previous["count"] += current["count"]
            previous["x"] = max(previous["x"], current["x"])
            blocks.pop()
    points = [(block["x"], block["sum"] / block["count"]) for block in blocks]
    merged: list[tuple[float, float]] = []
    for point in points:
        if merged and abs(merged[-1][1] - point[1]) <= 1e-12:
            merged[-1] = (max(merged[-1][0], point[0]), merged[-1][1])
            continue
        merged.append(point)
    return Calibrator(kind="isotonic", points=tuple(merged))


def platt_calibrate(
    scores: Sequence[float],
    labels: Sequence[int],
    iterations: int = 500,
    learning_rate: float = 0.1,
) -> Calibrator:
    if len(scores) != len(labels):
        raise ValueError("scores and labels must have the same length")
    if not scores:
        return Calibrator(kind="platt")
    checked = _checked(scores, "scores")
    targets = [float(label) for label in labels]
    prior = sum(targets) / len(targets)
    slope = 0.0
    intercept = math.log(max(prior, 1e-6) / max(1.0 - prior, 1e-6))
    steps = max(1, int(iterations))
    rate = float(learning_rate)
    for _ in range(steps):
        gradient_slope = 0.0
        gradient_intercept = 0.0
        for score, target in zip(checked, targets, strict=True):
            prediction = 1.0 / (1.0 + math.exp(-(slope * score + intercept)))
            error = prediction - target
            gradient_slope += error * score
            gradient_intercept += error
        slope -= rate * gradient_slope / len(checked)
        intercept -= rate * gradient_intercept / len(checked)
    if not math.isfinite(slope) or not math.isfinite(intercept):
        raise ValueError("platt calibration diverged")
    return Calibrator(kind="platt", slope=slope, intercept=intercept)


def apply_calibrator(calibrator: Calibrator, score: float) -> float:
    number = float(score)
    if not math.isfinite(number):
        raise ValueError("score must be finite")
    if calibrator.kind == "platt":
        value = 1.0 / (1.0 + math.exp(-(calibrator.slope * number + calibrator.intercept)))
        return min(1.0, max(0.0, value))
    points = calibrator.points
    if not points:
        return min(1.0, max(0.0, number))
    if number <= points[0][0]:
        return min(1.0, max(0.0, points[0][1]))
    if number >= points[-1][0]:
        return min(1.0, max(0.0, points[-1][1]))
    for index in range(len(points) - 1):
        left = points[index]
        right = points[index + 1]
        if left[0] <= number <= right[0]:
            span = right[0] - left[0]
            if span <= 0.0:
                return min(1.0, max(0.0, right[1]))
            ratio = (number - left[0]) / span
            value = left[1] + ratio * (right[1] - left[1])
            return min(1.0, max(0.0, value))
    return min(1.0, max(0.0, points[-1][1]))


def brier_score(probs: Sequence[float], labels: Sequence[int]) -> float:
    if len(probs) != len(labels):
        raise ValueError("probs and labels must have the same length")
    if not probs:
        return 0.0
    total = 0.0
    for probability, label in zip(probs, labels, strict=True):
        number = float(probability)
        if not math.isfinite(number):
            raise ValueError("probabilities must be finite")
        total += (number - float(label)) ** 2
    return total / len(probs)


def reliability_bins(
    probs: Sequence[float], labels: Sequence[int], n_bins: int = 10
) -> list[ReliabilityBin]:
    if len(probs) != len(labels):
        raise ValueError("probs and labels must have the same length")
    bins = max(1, int(n_bins))
    collected: list[list[float]] = [[] for _ in range(bins)]
    outcomes: list[list[float]] = [[] for _ in range(bins)]
    for probability, label in zip(probs, labels, strict=True):
        number = float(probability)
        if not math.isfinite(number):
            raise ValueError("probabilities must be finite")
        clamped = min(1.0, max(0.0, number))
        position = min(bins - 1, int(clamped * bins))
        collected[position].append(clamped)
        outcomes[position].append(float(label))
    result: list[ReliabilityBin] = []
    for index in range(bins):
        if not collected[index]:
            continue
        count = len(collected[index])
        mean_prediction = sum(collected[index]) / count
        observed_rate = sum(outcomes[index]) / count
        result.append(
            ReliabilityBin(
                index=index,
                count=count,
                mean_prediction=mean_prediction,
                observed_rate=observed_rate,
            )
        )
    return result
