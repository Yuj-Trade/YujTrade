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


def cpcv_full_paths(
    n_obs: int,
    groups: int,
    test_groups: int,
    label_horizon: int,
    embargo_pct: float,
) -> list[tuple[tuple[int, int, tuple[int, ...]], ...]]:
    splits = cpcv_splits(n_obs, groups, test_groups, label_horizon, embargo_pct)
    group_count = int(groups)
    selected = int(test_groups)
    bounds = _groups_bounds(int(n_obs), group_count)
    choices = list(combinations(range(group_count), selected))
    if len(choices) != len(splits):
        raise ValueError("split count does not match group combinations")
    occurrences: dict[int, list[int]] = {group: [] for group in range(group_count)}
    for split_index, choice in enumerate(choices):
        for group in choice:
            occurrences[group].append(split_index)
    phi = comb(group_count - 1, selected - 1)
    paths: list[tuple[tuple[int, int, tuple[int, ...]], ...]] = []
    for position in range(phi):
        segments: list[tuple[int, int, tuple[int, ...]]] = []
        for group in range(group_count):
            split_index = occurrences[group][position]
            start, end = bounds[group]
            segments.append((group, split_index, tuple(range(start, end))))
        paths.append(tuple(segments))
    return paths
