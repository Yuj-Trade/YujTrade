# Telegram /digest On-Demand Command

## Why

The daily digest is only sent on schedule; operators sometimes need the same text on demand without sending or mutating state.

## What Changes

- Refactor the pure text building of `maybe_send_daily_digest` into a function returning the digest text; the scheduled path stays byte-identical.
- Add admin-only `/digest` returning that text without sending anything or writing digest state.

## Impact

Affected specs: telegram-digest-on-demand (new). Affected code: `app/telegram_bot.py` (pure digest builder plus `/digest` handler), `app/daily_digest.py` if needed.
