import math
from itertools import combinations
from math import comb


def _groups_bounds(n_obs: int, groups: int) -> list[tuple[int, int]]:
    if groups < 2:
        raise ValueError("groups must be at least two")
    if n_obs < groups:
        raise ValueError("n_obs must be at least the number of groups")
    base = n_obs // groups
    remainder = n_obs % groups
    bounds: list[tuple[int, int]] = []
    start = 0
    for index in range(groups):
        size = base + (1 if index < remainder else 0)
        bounds.append((start, start + size))
        start += size
    return bounds


def cpcv_splits(
    n_obs: int,
    groups: int,
    test_groups: int,
    label_horizon: int,
    embargo_pct: float,
) -> list[tuple[tuple[int, ...], tuple[int, ...]]]:
    observations = int(n_obs)
    if observations < 2:
        raise ValueError("n_obs must be at least two")
    bounds = _groups_bounds(observations, int(groups))
    selected = int(test_groups)
    if selected < 1 or selected >= len(bounds):
        raise ValueError("test_groups must be between one and groups minus one")
    horizon = int(label_horizon)
    if horizon < 0:
        raise ValueError("label_horizon must not be negative")
    share = float(embargo_pct)
    if not math.isfinite(share) or share < 0.0 or share >= 1.0:
        raise ValueError("embargo_pct must be between zero and one")
    embargo = math.ceil(share * observations)

    paths: list[tuple[tuple[int, ...], tuple[int, ...]]] = []
    for choice in combinations(range(len(bounds)), selected):
        test_indices: set[int] = set()
        for position in choice:
            start, end = bounds[position]
            test_indices.update(range(start, end))
        train_indices: set[int] = set(range(observations)) - test_indices
        for position in choice:
            start, end = bounds[position]
            purge_start = max(0, start - horizon)
            train_indices.difference_update(range(purge_start, start))
            train_indices.difference_update(range(end, min(observations, end + embargo)))
        paths.append(
            (
                tuple(sorted(train_indices)),
                tuple(sorted(test_indices)),
            )
        )
    if not paths:
        raise ValueError("no CPCV paths were produced")
    return paths


def cpcv_path_count(groups: int, test_groups: int) -> int:
    return comb(int(groups), int(test_groups))
