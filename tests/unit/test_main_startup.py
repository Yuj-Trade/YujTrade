import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from config.settings import SecretsManager
from main import MainApp


def _stack(monkeypatch):
    config_manager = MagicMock()
    config_manager.get.side_effect = lambda key, default=None: default
    resource_manager = MagicMock()
    resource_manager.cleanup = AsyncMock()
    provider = MagicMock()
    provider.close = AsyncMock()
    service = MagicMock()
    service.cleanup = AsyncMock()
    stack = (config_manager, resource_manager, provider, service)

    async def _create():
        return stack

    monkeypatch.setattr("services.trading_service.create_trading_stack", _create)
    monkeypatch.setattr("common.metrics.start_metrics_server", lambda **kwargs: False)
    monkeypatch.setattr("common.metrics.init_sentry", lambda dsn: False)
    return service


@pytest.mark.parametrize(
    ("token", "admin"),
    [("", ""), ("token", ""), ("", "123")],
)
def test_missing_bot_credentials_exit_code_2_after_cleanup(tmp_path, monkeypatch, token, admin):
    monkeypatch.chdir(tmp_path)
    service = _stack(monkeypatch)
    monkeypatch.setattr(SecretsManager, "TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setattr(SecretsManager, "ADMIN_CHAT_ID", admin)
    with pytest.raises(SystemExit) as exc_info:
        asyncio.run(MainApp().run())
    assert exc_info.value.code == 2
    service.cleanup.assert_awaited_once()


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


def _app_with_regime(monkeypatch, has_artifact):
    app = MainApp()
    regime = MagicMock()
    regime.has_artifact = lambda symbol, timeframe: has_artifact
    app.trading_service = MagicMock(regime_model=regime)
    return app


@pytest.mark.parametrize("mode", ["shadow", "enforce"])
def test_meta_mode_without_feature_store_refuses_startup(mode):
    app = _app_with_regime(None, True)
    config = _Config({"meta_label_mode": mode, "feature_store_enabled": False})
    with pytest.raises(SystemExit) as exc_info:
        app._check_startup_dependencies(config)
    assert exc_info.value.code == 2


def test_startup_exits_2_when_salt_refused(monkeypatch):
    from config.logger import logger

    app = _app_with_regime(None, True)
    monkeypatch.setattr(SecretsManager, "ENCRYPTOR_SALT_REFUSED", True)
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="ERROR")
    try:
        with pytest.raises(SystemExit) as exc_info:
            app._check_startup_dependencies(_Config({}))
    finally:
        logger.remove(handler_id)
    assert exc_info.value.code == 2
    assert any("secret.salt" in event for event in events)


def test_salt_refusal_exits_before_stack_factory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(SecretsManager, "ENCRYPTOR_SALT_REFUSED", True)
    calls = []

    async def recording_create():
        calls.append(True)
        config_manager = MagicMock()
        config_manager.get.side_effect = lambda key, default=None: default
        return (
            config_manager,
            MagicMock(cleanup=AsyncMock()),
            MagicMock(close=AsyncMock()),
            MagicMock(cleanup=AsyncMock()),
        )

    monkeypatch.setattr("services.trading_service.create_trading_stack", recording_create)
    with pytest.raises(SystemExit) as exc_info:
        asyncio.run(MainApp().run())
    assert exc_info.value.code == 2
    assert calls == []


def test_validation_gate_enforce_without_consumer_refuses_startup():
    from config.logger import logger

    app = _app_with_regime(None, True)
    config = _Config({"meta_label_mode": "off", "validation_gate_mode": "enforce"})
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="ERROR")
    try:
        with pytest.raises(SystemExit) as exc_info:
            app._check_startup_dependencies(config)
    finally:
        logger.remove(handler_id)
    assert exc_info.value.code == 2
    assert any(
        "validation_gate_mode=enforce is not supported: owner acceptance pending (ADR-0018)"
        in event
        for event in events
    )


def test_validation_gate_shadow_without_consumer_warns_once():
    from config.logger import logger

    app = _app_with_regime(None, True)
    config = _Config({"meta_label_mode": "off", "validation_gate_mode": "shadow"})
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        app._check_startup_dependencies(config)
    finally:
        logger.remove(handler_id)
    matched = [event for event in events if "validation_gate_mode=shadow" in event]
    assert len(matched) == 1
    assert "gate evaluated for training promotion" in matched[0]
    assert "no effect on live signals" in matched[0]


def test_validation_gate_off_is_silent():
    from config.logger import logger

    app = _app_with_regime(None, True)
    config = _Config({"meta_label_mode": "off", "validation_gate_mode": "off"})
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        app._check_startup_dependencies(config)
    finally:
        logger.remove(handler_id)
    assert not any("validation_gate_mode=shadow" in event for event in events)


def test_meta_off_without_feature_store_is_never_refused():
    app = _app_with_regime(None, True)
    config = _Config({"meta_label_mode": "off", "feature_store_enabled": False})
    assert app._check_startup_dependencies(config) is None


def test_event_veto_without_llm_warns_once():
    from config.logger import logger

    app = _app_with_regime(None, True)
    config = _Config({"meta_label_mode": "off", "event_veto_mode": "enforce", "llm_enabled": False})
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        app._check_startup_dependencies(config)
    finally:
        logger.remove(handler_id)
    matched = [event for event in events if "llm_enabled" in event]
    assert len(matched) == 1


def _warning_events(app, config):
    from config.logger import logger

    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        app._check_startup_dependencies(config)
    finally:
        logger.remove(handler_id)
    return events


def test_veto_warning_names_llm_flag():
    app = _app_with_regime(None, True)
    config = _Config(
        {
            "meta_label_mode": "off",
            "event_veto_mode": "enforce",
            "llm_enabled": False,
            "event_extraction_enabled": True,
        }
    )
    matched = [event for event in _warning_events(app, config) if "llm_enabled" in event]
    assert len(matched) == 1


def test_veto_warning_names_extraction_flag():
    app = _app_with_regime(None, True)
    config = _Config(
        {
            "meta_label_mode": "off",
            "event_veto_mode": "shadow",
            "llm_enabled": True,
            "event_extraction_enabled": False,
        }
    )
    matched = [
        event for event in _warning_events(app, config) if "event_extraction_enabled" in event
    ]
    assert len(matched) == 1


def test_no_veto_warning_when_mode_off():
    app = _app_with_regime(None, True)
    config = _Config(
        {
            "meta_label_mode": "off",
            "event_veto_mode": "off",
            "llm_enabled": False,
            "event_extraction_enabled": False,
        }
    )
    events = _warning_events(app, config)
    assert not any(
        "llm_enabled" in event or "event_extraction_enabled" in event for event in events
    )


def test_event_veto_off_without_llm_does_not_warn():
    from config.logger import logger

    app = _app_with_regime(None, True)
    config = _Config({"meta_label_mode": "off", "event_veto_mode": "off", "llm_enabled": False})
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        app._check_startup_dependencies(config)
    finally:
        logger.remove(handler_id)
    assert not any("event veto" in event.lower() for event in events)


def test_regime_without_any_artifact_warns_once():
    from config.logger import logger

    app = _app_with_regime(None, False)
    config = _Config(
        {
            "meta_label_mode": "off",
            "regime_mode": "hmm",
            "symbols": ["BTC/USDT"],
            "timeframes": ["1h"],
        }
    )
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        app._check_startup_dependencies(config)
    finally:
        logger.remove(handler_id)
    matched = [event for event in events if "regime" in event.lower()]
    assert len(matched) == 1


def test_run_refuses_meta_without_feature_store_after_cleanup(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    service = _stack(monkeypatch)
    monkeypatch.setattr(SecretsManager, "TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setattr(SecretsManager, "ADMIN_CHAT_ID", "")

    async def _create():
        manager = MagicMock()
        values = {"meta_label_mode": "shadow", "feature_store_enabled": False}
        manager.get.side_effect = lambda key, default=None: values.get(key, default)
        return manager, MagicMock(cleanup=AsyncMock()), MagicMock(close=AsyncMock()), service

    monkeypatch.setattr("services.trading_service.create_trading_stack", _create)
    from config.logger import logger

    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="ERROR")
    try:
        with pytest.raises(SystemExit) as exc_info:
            asyncio.run(MainApp().run())
    finally:
        logger.remove(handler_id)
    assert exc_info.value.code == 2
    assert any("feature_store_enabled" in event for event in events)
    service.cleanup.assert_awaited_once()


def test_present_bot_credentials_start_without_exit_code(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _stack(monkeypatch)
    monkeypatch.setattr(SecretsManager, "TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setattr(SecretsManager, "ADMIN_CHAT_ID", "123")
    handler = MagicMock()
    handler.application.initialize = AsyncMock()
    handler.application.start = AsyncMock()
    handler.application.updater.start_polling = AsyncMock()
    handler.application.updater.running = False
    monkeypatch.setattr("main.TelegramBotHandler", MagicMock(return_value=handler))
    app = MainApp()

    async def _run():
        task = asyncio.create_task(app.run())
        for _ in range(1000):
            if app.bot_handler is not None:
                break
            await asyncio.sleep(0.01)
        assert app.bot_handler is handler
        app.shutdown_event.set()
        await asyncio.wait_for(task, timeout=30)

    asyncio.run(_run())
