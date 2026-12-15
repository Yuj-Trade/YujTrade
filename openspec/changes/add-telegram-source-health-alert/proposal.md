# Telegram Source-Health Alerts

## Why

Data-source degradation is only visible in logs; operators want plain-text alerts on healthy-to-degraded transitions and recoveries.

## What Changes

- Add default-off keys `source_health_alerts_enabled` and `source_health_alert_min_interval_minutes` (default 30), registered in `DEFAULT_CONFIG` and the profile schema.
- Add a pure transition function in `application/source_health_alerts.py` (per-source minimum interval, plain-text C2 alerts).
- Wire it into an existing periodic loop only if one exists; otherwise the wiring is BLOCKED as OD-SCHED-C8C9 and no scheduled job is created.

## Impact

Affected specs: telegram-source-health-alerts (new). Affected code: `application/source_health_alerts.py`, `config/settings.py` (defaults), `config/profile_schema.py`, `app/telegram_bot.py` (existing-loop wiring only), `docs/presentation-style.md` (C2).
