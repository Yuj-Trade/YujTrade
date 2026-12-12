import pytest

import strategy.regime_model as regime_model_module
from domain.regime_hmm import HMMParameters, filter_states
from strategy.regime_model import RegimeService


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
    )


def _service(monkeypatch, observations, mode="hmm", window=200):
    service = RegimeService(_Config({"regime_mode": mode, "regime_filter_window": window}))
    monkeypatch.setattr(service, "parameters_for", lambda symbol, timeframe: _params())
    monkeypatch.setattr(
        regime_model_module, "build_observations", lambda data, window=20: list(observations)
    )
    monkeypatch.setattr(
        regime_model_module,
        "standardize",
        lambda obs: (tuple(tuple(row) for row in obs), (0.0, 0.0), (1.0, 1.0)),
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


def test_default_filter_window_is_200():
    from config.settings import ConfigManager

    assert ConfigManager.DEFAULT_CONFIG["regime_filter_window"] == 200
