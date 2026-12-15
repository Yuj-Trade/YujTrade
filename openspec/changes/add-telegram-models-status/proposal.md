# Telegram /models Status Command

## Why

Operators cannot see from Telegram which model artifacts are registered, current, or valid across symbols and timeframes.

## What Changes

- Add admin-only `/models` iterating model types, `SYMBOLS`, and `TIME_FRAMES` from `common/constants.py`.
- Per combination report the current version or `none`, the version count, and verification (`valid`/`invalid`/`missing`) with no file paths; reply `no models registered` when nothing is registered.
- Page long output through `paginate_lines`; adapters never create directories or write.

## Impact

Affected specs: telegram-models-status (new). Affected code: `app/telegram_bot.py` (`/models` handler), `services/telegram_read_adapters.py` (model status adapter), `app/bot_i18n.py` (strings).
