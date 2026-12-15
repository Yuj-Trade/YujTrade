import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from telegram.constants import ParseMode

from app.telegram_bot import TelegramBotHandler
from domain.telegram_read_models import StudyStatus


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _FakePort:
    def __init__(self, status):
        self._status = status
        self.calls = 0

    async def latest(self):
        self.calls += 1
        return self._status


def _handler(port):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.config_manager = _Config({"ui_language": "en"})
    handler.trading_service = MagicMock()
    handler.admin_chat_id = "123"
    handler.validation_status_port = port
    return handler


def _update():
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = []
    return update, context


def _sent(update):
    return [str(call.args[0]) for call in update.message.reply_text.await_args_list]


def _run(handler, update, context, admin=True):
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=admin)):
        asyncio.run(handler.validation_command(update, context))


def test_validation_refuses_non_admin_without_port_calls():
    port = _FakePort(None)
    handler = _handler(port)
    update, context = _update()

    _run(handler, update, context, admin=False)

    assert port.calls == 0
    update.message.reply_text.assert_not_called()


def test_validation_no_trials_reply():
    handler = _handler(_FakePort(None))
    update, context = _update()

    _run(handler, update, context)

    assert _sent(update) == [r"No trials recorded\."]


def test_validation_shows_study_without_stats_when_not_stored():
    status = StudyStatus(study_id="s1", trials=3, best_value=1.25, deflated_sharpe=None, pbo=None)
    handler = _handler(_FakePort(status))
    update, context = _update()

    _run(handler, update, context)

    call = update.message.reply_text.await_args_list[0]
    assert call.kwargs["parse_mode"] == ParseMode.MARKDOWN_V2
    text = _sent(update)[0]
    assert "s1" in text and "3" in text and r"1\.25" in text
    assert "DSR" not in text


def test_validation_shows_stored_stats_when_present():
    status = StudyStatus(study_id="s1", trials=3, best_value=1.25, deflated_sharpe=0.99, pbo=0.1)
    handler = _handler(_FakePort(status))
    update, context = _update()

    _run(handler, update, context)

    assert "DSR" in _sent(update)[0]


def test_validation_unavailable_without_port():
    handler = _handler(None)
    update, context = _update()

    _run(handler, update, context)

    assert _sent(update) == [r"Service unavailable\."]
