import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from telegram.constants import ParseMode

from app.telegram_bot import TelegramBotHandler
from domain.telegram_read_models import ResolutionRow


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _FakePort:
    def __init__(self, rows):
        self._rows = rows
        self.calls = []

    async def recent(self, limit):
        self.calls.append(limit)
        return list(self._rows[:limit])


def _handler(port):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.config_manager = _Config({"ui_language": "en"})
    handler.trading_service = MagicMock()
    handler.admin_chat_id = "123"
    handler.outcome_history_port = port
    return handler


def _update(args=None):
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = list(args or [])
    return update, context


def _sent(update):
    return [str(call.args[0]) for call in update.message.reply_text.await_args_list]


_ROW = ResolutionRow(
    timestamp=datetime(2026, 2, 1, tzinfo=UTC),
    symbol="BTC/USDT",
    timeframe="1d",
    side="buy",
    kind="target",
    move_percent=7.692307692307692,
)


def _run(handler, update, context, admin=True):
    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=admin)):
        asyncio.run(handler.outcomes_command(update, context))


def test_outcomes_refuses_non_admin_without_port_calls():
    port = _FakePort([_ROW])
    handler = _handler(port)
    update, context = _update()

    _run(handler, update, context, admin=False)

    assert port.calls == []
    update.message.reply_text.assert_not_called()


def test_outcomes_invalid_limit_returns_usage():
    port = _FakePort([_ROW])
    handler = _handler(port)
    for bad in (["abc"], ["0"], ["21"], ["1.5"]):
        update, context = _update(bad)
        _run(handler, update, context)
        assert _sent(update) == [r"Usage: /outcomes \[1\-20\]"]
    assert port.calls == []


def test_outcomes_default_limit_is_10():
    port = _FakePort([_ROW])
    handler = _handler(port)
    update, context = _update()

    _run(handler, update, context)

    assert port.calls == [10]


def test_outcomes_formats_rows_with_signed_move():
    port = _FakePort([_ROW])
    handler = _handler(port)
    update, context = _update(["5"])

    _run(handler, update, context)

    call = update.message.reply_text.await_args_list[0]
    assert call.kwargs["parse_mode"] == ParseMode.MARKDOWN_V2
    text = _sent(update)[0]
    assert "BTC/USDT" in text
    assert "TARGET" not in text
    assert r"\+7\.69%" in text


def test_outcomes_empty_reply():
    port = _FakePort([])
    handler = _handler(port)
    update, context = _update()

    _run(handler, update, context)

    assert _sent(update) == [r"No outcomes recorded\."]


def test_outcomes_unavailable_without_port():
    handler = _handler(None)
    update, context = _update()

    _run(handler, update, context)

    assert _sent(update) == [r"Service unavailable\."]
