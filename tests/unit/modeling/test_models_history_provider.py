from types import SimpleNamespace

from data.warehouse import IndicatorHistoryWarehouse
from modeling.models import LSTMModel, XGBoostModel


class _FakeConfig:
    def get(self, key, default=None):
        return default


def test_xgboost_model_wires_a_history_warehouse_by_default(tmp_path):
    model = XGBoostModel("BTC/USDT", "1d", model_path=str(tmp_path), config_manager=_FakeConfig())
    provider = model.feature_engineer.history_provider
    assert isinstance(provider, IndicatorHistoryWarehouse)
    assert str(provider.path).endswith("indicator_history.db")
    assert model.feature_engineer.config_manager is model.config_manager


def test_lstm_model_uses_an_injected_history_provider(tmp_path):
    provider = SimpleNamespace(read=None, write_many=None)
    model = LSTMModel(
        "BTC/USDT",
        "1d",
        model_path=str(tmp_path),
        config_manager=_FakeConfig(),
        history_provider=provider,
    )
    assert model.feature_engineer.history_provider is provider


def test_xgboost_model_keeps_params_separate_from_wiring(tmp_path):
    model = XGBoostModel(
        "BTC/USDT",
        "1d",
        model_path=str(tmp_path),
        config_manager=_FakeConfig(),
        max_depth=3,
    )
    assert model.params["max_depth"] == 3
    assert "config_manager" not in model.params
    assert "history_provider" not in model.params
