# Telegram /events Feed Command

## Why

Extracted LLM events and the current veto map cannot be inspected from Telegram.

## What Changes

- Add a read-only recent-events reader if missing, newest first.
- Add admin-only `/events [severity]` listing recent events with severity (filtered and validated when given), plus the `EventVetoService.snapshot` map; reply with the disabled message when `llm_enabled` is false.

## Impact

Affected specs: telegram-event-feed (new). Affected code: `analysis/event_extractor.py` or the event store (read-only reader), `services/telegram_read_adapters.py`, `app/telegram_bot.py` (`/events` handler), `app/bot_i18n.py`.
