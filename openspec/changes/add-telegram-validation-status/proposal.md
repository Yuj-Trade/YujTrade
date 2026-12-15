# Telegram /validation Status Command

## Why

Trial study state (counts, best value, stored DSR/PBO) is invisible from Telegram even though the registry already stores it.

## What Changes

- Add a read-only latest-study summary to the trial registry if missing (read-only query only).
- Add admin-only `/validation` showing study id, trial count, and best value, with DSR/PBO only when stored; reply `no trials recorded` when empty. No statistics are computed.

## Impact

Affected specs: telegram-validation-status (new). Affected code: `backtesting/trial_registry.py` (read-only summary), `services/telegram_read_adapters.py`, `app/telegram_bot.py` (`/validation` handler), `app/bot_i18n.py`.
