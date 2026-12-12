import pytest

from domain.cpcv import _groups_bounds, cpcv_full_paths, cpcv_path_count, cpcv_splits


def test_path_count_matches_binomial_values():
    assert cpcv_path_count(6, 2) == 15
    assert cpcv_path_count(4, 1) == 4
    assert cpcv_path_count(5, 3) == 10
    assert cpcv_path_count(3, 3) == 1


def test_splits_without_purge_or_embargo_are_exact_partitions():
    paths = cpcv_splits(n_obs=12, groups=4, test_groups=1, label_horizon=0, embargo_pct=0.0)
    assert len(paths) == 4
    assert paths[0] == (tuple(range(3, 12)), (0, 1, 2))
    assert paths[1] == ((0, 1, 2, 6, 7, 8, 9, 10, 11), (3, 4, 5))
    assert paths[3] == (tuple(range(0, 9)), (9, 10, 11))


def test_purge_and_embargo_remove_train_indices_next_to_test_block():
    paths = cpcv_splits(n_obs=20, groups=4, test_groups=1, label_horizon=2, embargo_pct=0.1)
    train, test = paths[1]
    assert test == (5, 6, 7, 8, 9)
    assert train == (0, 1, 2, 12, 13, 14, 15, 16, 17, 18, 19)
    for train_indices, test_indices in paths:
        assert set(train_indices).isdisjoint(test_indices)


def test_uneven_groups_split_the_remainder_first():
    paths = cpcv_splits(n_obs=10, groups=3, test_groups=1, label_horizon=0, embargo_pct=0.0)
    assert paths[0][1] == (0, 1, 2, 3)
    assert paths[1][1] == (4, 5, 6)
    assert paths[2][1] == (7, 8, 9)


def test_full_paths_phi_and_segment_coverage():
    paths = cpcv_full_paths(n_obs=40, groups=5, test_groups=2, label_horizon=3, embargo_pct=0.05)
    assert len(paths) == 4
    bounds = _groups_bounds(40, 5)
    used_pairs = []
    for path in paths:
        assert [group for group, _split, _indices in path] == [0, 1, 2, 3, 4]
        all_indices = [index for _group, _split, indices in path for index in indices]
        assert sorted(all_indices) == list(range(40))
        for group, split_index, indices in path:
            assert list(indices) == list(range(bounds[group][0], bounds[group][1]))
            used_pairs.append((split_index, group))
    assert len(used_pairs) == len(set(used_pairs)) == 20


def test_full_paths_phi_formula():
    for groups, test_groups in [(6, 2), (6, 3), (4, 1), (7, 3)]:
        paths = cpcv_full_paths(
            n_obs=60, groups=groups, test_groups=test_groups, label_horizon=1, embargo_pct=0.0
        )
        from math import comb

        assert len(paths) == comb(groups - 1, test_groups - 1)
        assert len(paths) * groups == test_groups * cpcv_path_count(groups, test_groups)


def test_purge_and_embargo_leakage_none_in_any_split():
    splits = cpcv_splits(n_obs=40, groups=5, test_groups=2, label_horizon=3, embargo_pct=0.05)
    bounds = _groups_bounds(40, 5)
    embargo = 2
    for train, test in splits:
        train_set = set(train)
        for group in range(5):
            start, end = bounds[group]
            if start not in set(test):
                continue
            assert train_set.isdisjoint(range(max(0, start - 3), start))
            assert train_set.isdisjoint(range(end, min(40, end + embargo)))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"n_obs": 12, "groups": 1, "test_groups": 1, "label_horizon": 0, "embargo_pct": 0.0},
        {"n_obs": 2, "groups": 4, "test_groups": 1, "label_horizon": 0, "embargo_pct": 0.0},
        {"n_obs": 12, "groups": 4, "test_groups": 4, "label_horizon": 0, "embargo_pct": 0.0},
        {"n_obs": 12, "groups": 4, "test_groups": 1, "label_horizon": -1, "embargo_pct": 0.0},
        {"n_obs": 12, "groups": 4, "test_groups": 1, "label_horizon": 0, "embargo_pct": 1.0},
        {"n_obs": 12, "groups": 4, "test_groups": 1, "label_horizon": 0, "embargo_pct": -0.1},
    ],
)
def test_invalid_inputs_raise_value_error(kwargs):
    with pytest.raises(ValueError):
        cpcv_splits(**kwargs)
