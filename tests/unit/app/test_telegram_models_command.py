import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from telegram.constants import ParseMode

from app.telegram_bot import TelegramBotHandler
from domain.telegram_read_models import ModelStatusRow
from modeling.artifacts import ArtifactRegistry
from services.telegram_read_adapters import ModelStatusAdapter


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _FakePort:
    def __init__(self, rows):
        self._rows = rows
        self.calls = 0

    async def statuses(self):
        self.calls += 1
        return list(self._rows)


def _handler(port, lang="en"):
    handler = TelegramBotHandler.__new__(TelegramBotHandler)
    handler.config_manager = _Config({"ui_language": lang})
    handler.trading_service = MagicMock()
    handler.admin_chat_id = "123"
    handler.model_status_port = port
    return handler


def _update():
    update = MagicMock()
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = []
    return update, context


def _sent_texts(update):
    return [str(call.args[0]) for call in update.message.reply_text.await_args_list]


def _row(symbol, current, versions, verification):
    return ModelStatusRow(
        model_type="xgboost",
        symbol=symbol,
        timeframe="1h",
        current_version=current,
        versions=versions,
        verification=verification,
    )


async def test_models_adapter_creates_no_directory_for_missing_registry(tmp_path):
    root = tmp_path / "artifacts"
    adapter = ModelStatusAdapter(
        ArtifactRegistry(root),
        symbols=["BTC/USDT"],
        timeframes=["1h"],
        model_types=("xgboost",),
    )

    rows = await adapter.statuses()

    assert rows[0].verification == "missing"
    assert not root.exists()


def test_models_command_refuses_non_admin_without_port_calls():
    port = _FakePort([_row("BTC/USDT", "v1", 1, "valid")])
    handler = _handler(port)
    update, context = _update()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=False)):
        asyncio.run(handler.models_command(update, context))

    assert port.calls == 0
    update.message.reply_text.assert_not_called()


def test_models_command_empty_registry_reply():
    port = _FakePort([_row("BTC/USDT", None, 0, "missing")])
    handler = _handler(port)
    update, context = _update()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        asyncio.run(handler.models_command(update, context))

    call = update.message.reply_text.await_args_list[0]
    assert call.kwargs["parse_mode"] == ParseMode.MARKDOWN_V2
    assert _sent_texts(update) == [r"No models registered\."]


def test_models_command_mixed_valid_and_invalid():
    port = _FakePort(
        [
            _row("BTC/USDT", "v1", 2, "valid"),
            _row("ETH/USDT", "v9", 1, "invalid"),
            _row("SOL/USDT", None, 0, "missing"),
        ]
    )
    handler = _handler(port)
    update, context = _update()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        asyncio.run(handler.models_command(update, context))

    joined = "\n".join(_sent_texts(update))
    assert "BTC/USDT" in joined and "v1" in joined and "valid" in joined
    assert "ETH/USDT" in joined and "invalid" in joined
    assert "SOL/USDT" not in joined
    assert "artifacts" not in joined


def test_models_command_unavailable_without_port():
    handler = _handler(None)
    update, context = _update()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        asyncio.run(handler.models_command(update, context))

    assert _sent_texts(update) == [r"Service unavailable\."]


def test_models_command_pages_long_output():
    rows = [_row(f"S{i:03d}/USDT", f"v{i}", 1, "valid") for i in range(300)]
    port = _FakePort(rows)
    handler = _handler(port)
    update, context = _update()

    with patch.object(TelegramBotHandler, "_is_admin", AsyncMock(return_value=True)):
        asyncio.run(handler.models_command(update, context))

    texts = _sent_texts(update)
    assert len(texts) > 1
    assert all(len(text) <= 3800 for text in texts)
    joined = "\n".join(texts)
    assert "S000/USDT" in joined and "S299/USDT" in joined
