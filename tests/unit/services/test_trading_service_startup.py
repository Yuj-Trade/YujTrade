from types import SimpleNamespace

from config.settings import ConfigManager
from services.trading_service import TradingService
from strategy.regime_model import RegimeService
from utils.resource_manager import ResourceManager


def test_trading_service_init_wires_regime_model_before_signal_generator():
    service = TradingService(
        market_data_provider=SimpleNamespace(),
        config_manager=ConfigManager(),
        resource_manager=ResourceManager(),
    )

    assert isinstance(service.regime_model, RegimeService)
    assert service.signal_generator is not None
