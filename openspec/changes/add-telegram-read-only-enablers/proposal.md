# Telegram Read-Only Enablers

## Why

New read-only Telegram commands need shared paging, admin gating, typed read ports/adapters, and a bilingual string catalog without touching business logic or the composition root.

## What Changes

- Add `app/telegram_paging.py` with `paginate_lines(lines, limit=3800)`: atomic already-escaped lines, ordered chunks never exceeding the limit, `ValueError` on an oversize line.
- Add `domain/telegram_read_models.py` (frozen dataclasses), `application/telegram_read_ports.py` (Protocols), and `services/telegram_read_adapters.py` (read-only adapters over existing stores), wired into `TelegramBotHandler` from `main.py` as optional keyword arguments defaulting to `None`.
- Add `app/bot_i18n.py` with `t(lang, key, **kwargs)` and `BOT_STRINGS` keyed by `en` and `fa` with identical key sets.
- Update `docs/presentation-style.md` decision D6: profile and new command replies follow `profile_language`; the daily digest and profile were already bilingual.

## Impact

Affected specs: telegram-read-ports (new). Affected code: `app/telegram_paging.py`, `app/bot_i18n.py`, `domain/telegram_read_models.py`, `application/telegram_read_ports.py`, `services/telegram_read_adapters.py`, `app/telegram_bot.py` (ports only), `main.py` (existing construction site), `docs/presentation-style.md`.
