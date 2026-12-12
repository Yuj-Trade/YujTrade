import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import pytest

import strategy.regime_model as regime_model_module
from domain.regime_hmm import HMMParameters, filter_states
from strategy.regime_model import RegimeService, _load_parameters


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


def _params():
    return HMMParameters(
        means=((-1.0, 0.0), (1.0, 0.0)),
        variances=((0.5, 1.0), (0.5, 1.0)),
        transitions=((0.95, 0.05), (0.05, 0.95)),
        initial=(0.5, 0.5),
        log_likelihood_threshold=-1e9,
        state_names=("bear", "bull"),
        observation_mean=(0.0, 0.0),
        observation_deviation=(1.0, 1.0),
    )


def _service(monkeypatch, observations, mode="hmm", window=200):
    service = RegimeService(_Config({"regime_mode": mode, "regime_filter_window": window}))
    monkeypatch.setattr(service, "parameters_for", lambda symbol, timeframe: _params())
    monkeypatch.setattr(
        regime_model_module, "build_observations", lambda data, window=20: list(observations)
    )
    return service


def test_resolve_filters_over_history_not_last_observation(monkeypatch):
    observations = [(-1.0, 0.0)] * 30 + [(0.3, 0.0)]
    service = _service(monkeypatch, observations)
    resolved = service.resolve(None, {"market_type": "neutral"}, "BTC/USDT", "1h")
    assert resolved["hmm_state"] == "bear"
    assert resolved["hmm_confidence"] == pytest.approx(0.8140107677348194)
    assert resolved["hmm_unknown"] is False


def test_filter_window_limits_the_history(monkeypatch):
    observations = [(-1.0, 0.0)] * 30 + [(0.3, 0.0)]
    service = _service(monkeypatch, observations, window=5)
    resolved = service.resolve(None, {"market_type": "neutral"}, "BTC/USDT", "1h")
    expected = filter_states(observations[-5:], _params(), (0.0, 0.0), (1.0, 1.0))[-1]
    assert resolved["hmm_state"] == expected["state"]
    assert resolved["hmm_confidence"] == pytest.approx(expected["confidence"])


def test_heuristic_mode_returns_heuristic_unchanged(monkeypatch):
    service = _service(monkeypatch, [(-1.0, 0.0)] * 5, mode="heuristic")
    heuristic = {"market_type": "bullish", "trend_strength": "STRONG"}
    assert service.resolve(None, heuristic, "BTC/USDT", "1h") == heuristic


def test_repeated_resolve_is_deterministic(monkeypatch):
    observations = [(-1.0, 0.0)] * 30 + [(0.3, 0.0)]
    service = _service(monkeypatch, observations)
    first = service.resolve(None, {"market_type": "neutral"}, "BTC/USDT", "1h")
    second = service.resolve(None, {"market_type": "neutral"}, "BTC/USDT", "1h")
    assert first["hmm_state"] == second["hmm_state"] == "bear"
    assert first["hmm_confidence"] == pytest.approx(second["hmm_confidence"])


def test_filter_window_must_be_at_least_two():
    with pytest.raises(ValueError):
        RegimeService(_Config({"regime_mode": "hmm", "regime_filter_window": 1}))


def _params_with_stats(mean=(0.0, 0.0), deviation=(1.0, 1.0)):
    return replace(_params(), observation_mean=mean, observation_deviation=deviation)


def _stored_stats_service(monkeypatch, observations, parameters):
    service = RegimeService(_Config({"regime_mode": "hmm", "regime_filter_window": 200}))
    monkeypatch.setattr(service, "parameters_for", lambda symbol, timeframe: parameters)
    monkeypatch.setattr(
        regime_model_module, "build_observations", lambda data, window=20: list(observations)
    )
    return service


def test_resolve_uses_stored_standardization_statistics(monkeypatch):
    observations = [(-1.0, 0.0)] * 30 + [(0.3, 0.0)]
    service = _stored_stats_service(monkeypatch, observations, _params_with_stats())
    resolved = service.resolve(None, {"market_type": "neutral"}, "BTC/USDT", "1h")
    assert resolved["hmm_state"] == "bear"
    assert resolved["hmm_confidence"] == pytest.approx(0.8140107677348194)


def test_resolve_state_uses_stored_stats_not_window_content(monkeypatch):
    shifted = [(2.0, 0.0)] * 30 + [(3.3, 0.0)]
    service = _stored_stats_service(monkeypatch, shifted, _params_with_stats())
    resolved = service.resolve(None, {"market_type": "neutral"}, "BTC/USDT", "1h")
    assert resolved["hmm_state"] == "bull"


def test_load_parameters_requires_standardization_statistics(tmp_path):
    payload = {
        "means": [[-1.0, 0.0], [1.0, 0.0]],
        "variances": [[0.5, 1.0], [0.5, 1.0]],
        "transitions": [[0.95, 0.05], [0.05, 0.95]],
        "initial": [0.5, 0.5],
        "log_likelihood_threshold": -1e9,
        "state_names": ["bear", "bull"],
    }
    (tmp_path / "regime_hmm.json").write_text(json.dumps(payload), encoding="utf-8")
    assert _load_parameters(tmp_path) is None


def test_payload_round_trips_standardization_statistics(tmp_path):
    root = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location(
        "train_regime_under_test", root / "scripts" / "train_regime.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parameters = _params_with_stats(mean=(0.25, -1.5), deviation=(2.0, 3.0))
    payload = module._payload(parameters, -12.5, -3.25)
    assert payload["observation_mean"] == [0.25, -1.5]
    assert payload["observation_deviation"] == [2.0, 3.0]
    (tmp_path / "regime_hmm.json").write_text(json.dumps(payload), encoding="utf-8")
    loaded = _load_parameters(tmp_path)
    assert loaded.observation_mean == (0.25, -1.5)
    assert loaded.observation_deviation == (2.0, 3.0)


def test_default_filter_window_is_200():
    from config.settings import ConfigManager

    assert ConfigManager.DEFAULT_CONFIG["regime_filter_window"] == 200
