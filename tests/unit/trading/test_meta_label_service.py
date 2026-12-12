import os
from types import SimpleNamespace

import trading.meta_label_service as meta_module
from common.artifact_cache import ArtifactCache
from trading.meta_label_service import MetaLabelService


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _FakeRegistry:
    def __init__(self, directory):
        self.directory = directory

    def current_dir(self, *args):
        return self.directory


def test_model_for_reloads_after_refresh_and_mtime_change(tmp_path, monkeypatch):
    now = [7000.0]
    service = MetaLabelService(
        _Config({"meta_label_mode": "enforce", "artifact_refresh_seconds": 300}),
        feature_store_path=tmp_path / "feature_store.db",
    )
    service._artifact_cache = ArtifactCache(refresh_seconds=300, clock=lambda: now[0])
    registry = _FakeRegistry(None)
    service.registry = registry
    calls = []

    def fake_load(directory):
        calls.append(directory)
        return SimpleNamespace(fit=SimpleNamespace())

    monkeypatch.setattr(meta_module, "load_model", fake_load)
    assert service.model_for("BTC/USDT", "1h") is None
    registry.directory = tmp_path
    assert service.model_for("BTC/USDT", "1h") is None
    assert calls == []
    now[0] += 300
    first = service.model_for("BTC/USDT", "1h")
    assert first is not None
    assert service.model_for("BTC/USDT", "1h") is first
    assert len(calls) == 1
    os.utime(tmp_path, (1000.0, 1000.0))
    assert service.model_for("BTC/USDT", "1h") is not first
    assert len(calls) == 2
