# Telegram Weekly Report

## Why

Operators want a weekly paper-performance summary pushed through the existing plain-text notification channel.

## What Changes

- Add default-off key `weekly_report_enabled`, registered in `DEFAULT_CONFIG` and the profile schema.
- Build the report text from `application/performance_report.py` and send via the C2 channel (`TelegramOutcomeNotifier.send`).
- Wire sending into an existing periodic loop only if one exists; otherwise wiring is BLOCKED as OD-SCHED-C8C9 and no scheduled job is created.

## Impact

Affected specs: telegram-weekly-report (new). Affected code: `application/performance_report.py` (text use only), a weekly-report builder in `application/`, `config/settings.py`, `config/profile_schema.py`, `app/telegram_bot.py` (existing-loop wiring only).
