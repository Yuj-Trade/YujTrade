import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from telegram.constants import ParseMode

from app.daily_digest import build_digest_text
from app.telegram_bot import TelegramBotHandler


class _Config:
    def __init__(self, values):
        self._values = values
        self.config = dict(values)

    def get(self, key, default=None):
        return self._values.get(key, default)


def _handler(ledger, lang="en"):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.config_manager = _Config({"ui_language": lang})
    handler.trading_service = SimpleNamespace(performance_ledger=ledger)
    handler.admin_chat_id = "123"
    handler._digest_sent_for = ""
    handler._send_message_with_retry = AsyncMock(return_value=True)
    return handler


def _ledger(records, open_positions):
    ledger = MagicMock()
    ledger.load_resolutions = AsyncMock(return_value=records)
    ledger.load_open_positions = AsyncMock(return_value=open_positions)
    return ledger


def _update():
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = []
    return update, context


def test_digest_text_matches_scheduled_builder_byte_for_byte():
    handler = _handler(None)
    counts = {"target": 2, "stop": 1, "expired": 3}

    assert handler._digest_text(4, counts, handler.config_manager) == build_digest_text(
        4, counts, "en"
    )

    fa_handler = _handler(None, lang="fa")
    assert fa_handler._digest_text(4, counts, fa_handler.config_manager) == build_digest_text(
        4, counts, "fa"
    )


def test_digest_command_returns_text_without_sending_or_state():
    records = [
        SimpleNamespace(exit_reason="target"),
        SimpleNamespace(exit_reason="target"),
        SimpleNamespace(exit_reason="stop"),
    ]
    handler = _handler(_ledger(records, [object(), object()]))
    update, context = _update()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        asyncio.run(handler.digest_command(update, context))

    call = update.message.reply_text.await_args_list[0]
    assert call.kwargs["parse_mode"] == ParseMode.MARKDOWN_V2
    text = str(call.args[0])
    assert "Open positions: 2" in text
    assert "targets 2" in text
    handler._send_message_with_retry.assert_not_called()
    assert handler._digest_sent_for == ""


def test_digest_command_refuses_non_admin_without_ledger_calls():
    ledger = _ledger([], [])
    handler = _handler(ledger)
    update, context = _update()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=False)):
        asyncio.run(handler.digest_command(update, context))

    ledger.load_resolutions.assert_not_called()
    update.message.reply_text.assert_not_called()
    handler._send_message_with_retry.assert_not_called()


def test_digest_command_without_ledger_reports_zeroes():
    handler = _handler(None)
    update, context = _update()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        asyncio.run(handler.digest_command(update, context))

    text = str(update.message.reply_text.await_args_list[0].args[0])
    assert "Open positions: 0" in text
    assert handler._digest_sent_for == ""
