import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from telegram.constants import ParseMode

from app.telegram_bot import TelegramBotHandler
from domain.telegram_read_models import EventRow


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _FakePort:
    def __init__(self, rows, veto=None):
        self._rows = rows
        self._veto = veto or {}
        self.calls = []

    async def recent(self, limit, severity=None):
        self.calls.append((limit, severity))
        return list(self._rows)

    def veto_map(self):
        return dict(self._veto)


def _handler(port, llm_enabled=True):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.config_manager = _Config({"ui_language": "en", "llm_enabled": llm_enabled})
    handler.trading_service = MagicMock()
    handler.admin_chat_id = "123"
    handler.event_feed_port = port
    return handler


def _update(args=None):
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = list(args or [])
    return update, context


def _sent(update):
    return [str(call.args[0]) for call in update.message.reply_text.await_args_list]


def _run(handler, update, context, admin=True):
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=admin)):
        asyncio.run(handler.events_command(update, context))


_ROW = EventRow(
    severity=5,
    symbol="BTC",
    event_type="hack",
    direction="bearish",
    published_at=datetime(2026, 2, 1, tzinfo=UTC),
)


def test_events_disabled_when_llm_off_without_port_calls():
    port = _FakePort([_ROW])
    handler = _handler(port, llm_enabled=False)
    update, context = _update()

    _run(handler, update, context)

    assert port.calls == []
    assert _sent(update) == [r"Event feed disabled \(llm\_enabled is false\)\."]


def test_events_refuses_non_admin():
    port = _FakePort([_ROW])
    handler = _handler(port)
    update, context = _update()

    _run(handler, update, context, admin=False)

    assert port.calls == []
    update.message.reply_text.assert_not_called()


def test_events_empty_reply():
    handler = _handler(_FakePort([]))
    update, context = _update()

    _run(handler, update, context)

    assert _sent(update) == [r"No events recorded\."]


def test_events_severity_filter_and_veto_map():
    port = _FakePort([_ROW], veto={"BTC": "hack"})
    handler = _handler(port)
    update, context = _update(["4"])

    _run(handler, update, context)

    call = update.message.reply_text.await_args_list[0]
    assert call.kwargs["parse_mode"] == ParseMode.MARKDOWN_V2
    assert port.calls == [(10, 4)]
    text = _sent(update)[0]
    assert "5 BTC hack bearish" in text
    assert "Veto map:" in text
    assert "BTC: hack" in text


def test_events_invalid_severity_returns_usage_without_port_calls():
    port = _FakePort([_ROW])
    handler = _handler(port)
    for bad in (["abc"], ["0"], ["6"]):
        update, context = _update(bad)
        _run(handler, update, context)
        assert _sent(update) == [r"Invalid severity: use an integer from 1 to 5\."]
    assert port.calls == []


def test_events_unavailable_without_port():
    handler = _handler(None)
    update, context = _update()

    _run(handler, update, context)

    assert _sent(update) == [r"Service unavailable\."]
