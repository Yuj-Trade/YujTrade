import math
from collections.abc import Sequence
from dataclasses import dataclass

TWO_PI = 2.0 * math.pi


@dataclass(frozen=True)
class HMMParameters:
    means: tuple[tuple[float, float], ...]
    variances: tuple[tuple[float, float], ...]
    transitions: tuple[tuple[float, ...], ...]
    initial: tuple[float, ...]
    log_likelihood_threshold: float
    state_names: tuple[str, ...]
    observation_mean: tuple[float, ...] = ()
    observation_deviation: tuple[float, ...] = ()


def _mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def _variance(values: Sequence[float], mean: float | None = None) -> float:
    center = _mean(values) if mean is None else mean
    return math.fsum((value - center) ** 2 for value in values) / len(values)


def standardize(
    observations: Sequence[Sequence[float]],
) -> tuple[tuple[tuple[float, float], ...], tuple[float, float], tuple[float, float]]:
    if not observations:
        raise ValueError("observations must not be empty")
    for row in observations:
        if len(row) != 2:
            raise ValueError("observations must be two-dimensional")
    first = [float(row[0]) for row in observations]
    second = [float(row[1]) for row in observations]
    mean = (_mean(first), _mean(second))
    deviation = (
        math.sqrt(max(_variance(first, mean[0]), 1e-12)),
        math.sqrt(max(_variance(second, mean[1]), 1e-12)),
    )
    scaled = tuple(
        (
            (float(row[0]) - mean[0]) / deviation[0],
            (float(row[1]) - mean[1]) / deviation[1],
        )
        for row in observations
    )
    return scaled, mean, deviation


def _initial_parameters(
    scaled: Sequence[Sequence[float]], states: int
) -> tuple[tuple[tuple[float, float], ...], tuple[tuple[float, float], ...]]:
    ordered = sorted(scaled, key=lambda row: row[0])
    size = len(ordered)
    chunk = max(1, size // states)
    means: list[tuple[float, float]] = []
    variances: list[tuple[float, float]] = []
    for index in range(states):
        start = min(index * chunk, size)
        end = min(start + chunk, size) if index < states - 1 else size
        block = [tuple(row) for row in ordered[start:end]]
        if not block:
            block = [tuple(row) for row in ordered[-1:]]
        first = [row[0] for row in block]
        second = [row[1] for row in block]
        means.append((_mean(first), _mean(second)))
        variances.append((max(_variance(first), 1e-6), max(_variance(second), 1e-6)))
    return tuple(means), tuple(variances)


def _gaussian_log_probability(value: float, mean: float, variance: float) -> float:
    if variance <= 0.0:
        raise ValueError("variance must be positive")
    return -0.5 * (math.log(TWO_PI * variance) + (value - mean) ** 2 / variance)


def _emission(
    observation: Sequence[float],
    means: Sequence[Sequence[float]],
    variances: Sequence[Sequence[float]],
) -> list[float]:
    result: list[float] = []
    for index in range(len(means)):
        total = 0.0
        for dimension in range(len(observation)):
            total += _gaussian_log_probability(
                observation[dimension],
                means[index][dimension],
                variances[index][dimension],
            )
        result.append(total)
    return result


def _forward(
    observations: Sequence[Sequence[float]],
    parameters: HMMParameters,
) -> tuple[list[list[float]], list[float], float]:
    states = len(parameters.means)
    scales: list[float] = []
    logs: list[list[float]] = []
    emissions = _emission(observations[0], parameters.means, parameters.variances)
    previous = [parameters.initial[index] * math.exp(emissions[index]) for index in range(states)]
    total = math.fsum(previous)
    if total <= 0.0:
        raise ValueError("forward pass collapsed")
    scales.append(total)
    logs.append([value / total for value in previous])
    for observation in observations[1:]:
        emissions = _emission(observation, parameters.means, parameters.variances)
        current: list[float] = []
        for index in range(states):
            weight = math.fsum(
                logs[-1][previous_index] * parameters.transitions[previous_index][index]
                for previous_index in range(states)
            )
            current.append(weight * math.exp(emissions[index]))
        total = math.fsum(current)
        if total <= 0.0:
            raise ValueError("forward pass collapsed")
        scales.append(total)
        logs.append([value / total for value in current])
    log_likelihood = math.fsum(math.log(scale) for scale in scales)
    return logs, scales, log_likelihood


def _backward(
    observations: Sequence[Sequence[float]],
    parameters: HMMParameters,
    scales: Sequence[float],
) -> list[list[float]]:
    states = len(parameters.means)
    length = len(observations)
    result: list[list[float]] = [[0.0] * states for _ in range(length)]
    result[length - 1] = [1.0] * states
    for position in range(length - 2, -1, -1):
        emissions = _emission(observations[position + 1], parameters.means, parameters.variances)
        for index in range(states):
            total = 0.0
            for next_index in range(states):
                total += (
                    parameters.transitions[index][next_index]
                    * math.exp(emissions[next_index])
                    * result[position + 1][next_index]
                )
            result[position][index] = total / scales[position + 1]
    return result


def _baum_welch(
    observations: Sequence[Sequence[float]],
    means: Sequence[Sequence[float]],
    variances: Sequence[Sequence[float]],
    iterations: int,
    diagonal_transition: float,
) -> tuple[HMMParameters, float]:
    states = len(means)
    size = len(observations)
    off_diagonal = max(0.0, min(1.0, (1.0 - diagonal_transition) / max(1, states - 1)))
    transitions = tuple(
        tuple(diagonal_transition if row == column else off_diagonal for column in range(states))
        for row in range(states)
    )
    parameters = HMMParameters(
        means=tuple((float(row[0]), float(row[1])) for row in means),
        variances=tuple((float(row[0]), float(row[1])) for row in variances),
        transitions=transitions,
        initial=tuple(1.0 / states for _ in range(states)),
        log_likelihood_threshold=0.0,
        state_names=tuple(f"state_{index}" for index in range(states)),
    )
    log_likelihood = 0.0
    for _ in range(max(1, int(iterations))):
        logs, scales, log_likelihood = _forward(observations, parameters)
        backward = _backward(observations, parameters, scales)
        gamma = [
            [logs[position][index] * backward[position][index] for index in range(states)]
            for position in range(size)
        ]
        for position in range(size):
            total = math.fsum(gamma[position])
            if total <= 0.0:
                continue
            gamma[position] = [value / total for value in gamma[position]]
        new_initial = list(gamma[0])
        new_transitions = [[0.0] * states for _ in range(states)]
        for row in range(states):
            row_total = math.fsum(gamma[position][row] for position in range(size - 1))
            if row_total <= 0.0:
                new_transitions[row][row] = 1.0
                continue
            for column in range(states):
                numerator = 0.0
                for position in range(size - 1):
                    emissions = _emission(
                        observations[position + 1],
                        parameters.means,
                        parameters.variances,
                    )
                    numerator += (
                        logs[position][row]
                        * parameters.transitions[row][column]
                        * math.exp(emissions[column])
                        * backward[position + 1][column]
                        / scales[position + 1]
                    )
                value = numerator / row_total
                new_transitions[row][column] = max(1e-6, min(1.0, value))
            row_sum = math.fsum(new_transitions[row])
            if row_sum > 0.0:
                new_transitions[row] = [value / row_sum for value in new_transitions[row]]
        new_means = [[0.0, 0.0] for _ in range(states)]
        new_variances = [[1e-6, 1e-6] for _ in range(states)]
        for index in range(states):
            weight_total = math.fsum(gamma[position][index] for position in range(size))
            if weight_total <= 0.0:
                continue
            for dimension in range(2):
                new_means[index][dimension] = (
                    math.fsum(
                        gamma[position][index] * observations[position][dimension]
                        for position in range(size)
                    )
                    / weight_total
                )
                new_variances[index][dimension] = max(
                    1e-6,
                    math.fsum(
                        gamma[position][index]
                        * (observations[position][dimension] - new_means[index][dimension]) ** 2
                        for position in range(size)
                    )
                    / weight_total,
                )
        parameters = HMMParameters(
            means=tuple((float(row[0]), float(row[1])) for row in new_means),
            variances=tuple((float(row[0]), float(row[1])) for row in new_variances),
            transitions=tuple(tuple(row) for row in new_transitions),
            initial=tuple(max(1e-6, value) for value in new_initial),
            log_likelihood_threshold=0.0,
            state_names=tuple(f"state_{index}" for index in range(states)),
        )
        total_initial = math.fsum(parameters.initial)
        if total_initial > 0.0:
            parameters = HMMParameters(
                means=parameters.means,
                variances=parameters.variances,
                transitions=parameters.transitions,
                initial=tuple(value / total_initial for value in parameters.initial),
                log_likelihood_threshold=0.0,
                state_names=parameters.state_names,
            )
    return parameters, log_likelihood


def _percentile(values: Sequence[float], percent: float) -> float:
    if not values:
        raise ValueError("values must not be empty")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * (percent / 100.0)
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    ratio = position - lower
    return ordered[lower] + ratio * (ordered[upper] - ordered[lower])


def fit_regime(
    observations: Sequence[Sequence[float]],
    states: int,
    iterations: int,
    unknown_percentile: float,
    diagonal_transition: float = 0.9,
) -> tuple[HMMParameters, float, float]:
    if states < 2:
        raise ValueError("states must be at least two")
    if len(observations) < states:
        raise ValueError("observations must outnumber the states")
    scaled, mean, deviation = standardize(observations)
    means, variances = _initial_parameters(scaled, states)
    parameters, log_likelihood = _baum_welch(
        scaled, means, variances, iterations, diagonal_transition
    )
    scores = [max(_emission(row, parameters.means, parameters.variances)) for row in scaled]
    threshold = _percentile(scores, unknown_percentile)
    names = state_names(parameters.means)
    return (
        HMMParameters(
            means=parameters.means,
            variances=parameters.variances,
            transitions=parameters.transitions,
            initial=parameters.initial,
            log_likelihood_threshold=threshold,
            state_names=names,
            observation_mean=(float(mean[0]), float(mean[1])),
            observation_deviation=(float(deviation[0]), float(deviation[1])),
        ),
        log_likelihood,
        threshold,
    )


def state_names(means: Sequence[Sequence[float]]) -> tuple[str, ...]:
    if len(means) == 3:
        ordered = sorted(range(len(means)), key=lambda index: means[index][0])
        names = ["bear", "neutral", "bull"]
        result = [""] * len(means)
        for position, index in enumerate(ordered):
            result[index] = names[position]
        return tuple(result)
    return tuple(f"state_{index}" for index in range(len(means)))


def filter_states(
    observations: Sequence[Sequence[float]],
    parameters: HMMParameters,
    mean: Sequence[float],
    deviation: Sequence[float],
) -> list[dict[str, float | str | bool]]:
    if not observations:
        return []
    scaled = [
        (
            (float(row[0]) - mean[0]) / deviation[0],
            (float(row[1]) - mean[1]) / deviation[1],
        )
        for row in observations
    ]
    states = len(parameters.means)
    posterior = list(parameters.initial)
    result: list[dict[str, float | str | bool]] = []
    for position, observation in enumerate(scaled):
        emissions = _emission(observation, parameters.means, parameters.variances)
        updated = [posterior[index] * math.exp(emissions[index]) for index in range(states)]
        total = math.fsum(updated)
        if total <= 0.0:
            posterior = list(parameters.initial)
        else:
            posterior = [value / total for value in updated]
            advanced = [
                math.fsum(
                    posterior[previous] * parameters.transitions[previous][index]
                    for previous in range(states)
                )
                for index in range(states)
            ]
            advanced_total = math.fsum(advanced)
            if advanced_total > 0.0:
                posterior = [value / advanced_total for value in advanced]
        best = max(range(states), key=lambda index: posterior[index])
        result.append(
            {
                "state": parameters.state_names[best],
                "confidence": posterior[best],
                "unknown": max(emissions) < parameters.log_likelihood_threshold,
                "position": position,
            }
        )
    return result


def calibrate_state_multipliers(
    state_stats: dict[str, tuple[int, int]],
    overall_win_rate: float,
    min_samples: int,
    lo: float,
    hi: float,
) -> dict[str, float]:
    if overall_win_rate <= 0.0:
        raise ValueError("overall_win_rate must be positive")
    floor = min(float(lo), float(hi))
    ceiling = max(float(lo), float(hi))
    multipliers: dict[str, float] = {}
    for state, (wins, total) in state_stats.items():
        if total < int(min_samples):
            multipliers[state] = 1.0
            continue
        rate = wins / total
        value = rate / overall_win_rate
        multipliers[state] = min(ceiling, max(floor, value))
    return multipliers
