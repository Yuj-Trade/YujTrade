# Telegram /outcomes Command

## Why

Recent signal resolutions are only visible indirectly; operators need a bounded, read-only recent-outcomes view from Telegram.

## What Changes

- Add `SignalTracker.recent_resolutions(limit)` as a pure read (no prune/rotate/write).
- Add admin-only `/outcomes [n]` (integer 1-20, default 10; invalid input returns a usage message) listing timestamp, symbol, timeframe, side, exit kind, and signed move percent via `format_percent(value, signed=True)`.

## Impact

Affected specs: telegram-signal-outcomes (new). Affected code: `strategy/signal_tracker.py` (read method), `services/telegram_read_adapters.py`, `app/telegram_bot.py` (`/outcomes` handler), `app/bot_i18n.py`.
