import pytest

from common.artifact_cache import ArtifactCache


def test_none_result_is_cached_until_refresh_interval():
    now = [1000.0]
    cache = ArtifactCache(refresh_seconds=300, clock=lambda: now[0])
    calls = []

    def loader():
        calls.append(1)
        return None

    assert cache.get("k", loader, ("", None)) is None
    assert cache.get("k", loader, ("", None)) is None
    assert len(calls) == 1
    now[0] += 299
    assert cache.get("k", loader, ("", None)) is None
    assert len(calls) == 1
    now[0] += 1
    assert cache.get("k", loader, ("", None)) is None
    assert len(calls) == 2


def test_artifact_created_after_miss_loads_only_after_refresh():
    now = [2000.0]
    cache = ArtifactCache(refresh_seconds=60, clock=lambda: now[0])
    state = {"value": None}
    calls = []

    def loader():
        calls.append(1)
        return state["value"]

    assert cache.get("k", loader, ("", None)) is None
    state["value"] = "loaded"
    assert cache.get("k", loader, ("path", 123.0)) is None
    assert len(calls) == 1
    now[0] += 60
    assert cache.get("k", loader, ("path", 123.0)) == "loaded"
    assert len(calls) == 2


def test_fingerprint_change_reloads_cached_value():
    now = [3000.0]
    cache = ArtifactCache(refresh_seconds=300, clock=lambda: now[0])
    values = iter(["first", "second"])
    calls = []

    def loader():
        value = next(values)
        calls.append(value)
        return value

    assert cache.get("k", loader, ("path", 1.0)) == "first"
    assert cache.get("k", loader, ("path", 1.0)) == "first"
    assert len(calls) == 1
    assert cache.get("k", loader, ("path", 2.0)) == "second"
    assert len(calls) == 2


def test_zero_refresh_reloads_none_every_time():
    cache = ArtifactCache(refresh_seconds=0, clock=lambda: 42.0)
    calls = []

    def loader():
        calls.append(1)
        return None

    cache.get("k", loader, ("", None))
    cache.get("k", loader, ("", None))
    assert len(calls) == 2


def test_negative_refresh_is_rejected():
    with pytest.raises(ValueError):
        ArtifactCache(refresh_seconds=-1)
