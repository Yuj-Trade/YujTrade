import pytest

from config.settings import ConfigManager
from trading.event_veto import EventVetoService


def _service(tmp_path, mode):
    manager = ConfigManager(config_path=str(tmp_path / "config.json"))
    manager.set("event_veto_mode", mode)
    path = tmp_path / "llm_events.db"
    path.write_bytes(b"not a sqlite database")
    return EventVetoService(manager, symbols=["BTC/USDT"], path=path)


async def test_blocked_assets_raises_on_unreadable_store(tmp_path):
    service = _service(tmp_path, "enforce")
    with pytest.raises(RuntimeError, match="event veto read failed"):
        await service.blocked_assets()


async def test_blocked_assets_in_shadow_mode_returns_empty_on_failure(tmp_path):
    service = _service(tmp_path, "shadow")
    assert await service.blocked_assets() == {}


async def test_blocked_assets_returns_empty_when_store_is_missing(tmp_path):
    manager = ConfigManager(config_path=str(tmp_path / "config.json"))
    manager.set("event_veto_mode", "enforce")
    service = EventVetoService(manager, symbols=["BTC/USDT"], path=tmp_path / "missing.db")
    assert await service.blocked_assets() == {}
