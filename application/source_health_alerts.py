from collections.abc import Mapping
from datetime import datetime, timedelta


def evaluate_source_health_alerts(
    previous: Mapping[str, str],
    current: Mapping[str, str],
    last_alert_at: Mapping[str, datetime],
    now: datetime,
    min_interval_minutes: float = 30.0,
    enabled: bool = True,
) -> tuple[list[str], dict[str, datetime]]:
    updated = dict(last_alert_at)
    if not enabled:
        return [], updated
    cutoff = timedelta(minutes=float(min_interval_minutes))
    alerts: list[str] = []
    for name in sorted(current):
        previous_status = previous.get(name)
        current_status = current[name]
        if previous_status is None or previous_status == current_status:
            continue
        if previous_status == "healthy" and current_status == "degraded":
            text = f"Source {name} degraded"
        elif previous_status == "degraded" and current_status == "healthy":
            text = f"Source {name} recovered"
        else:
            continue
        last = updated.get(name)
        if last is not None and now - last < cutoff:
            continue
        alerts.append(text)
        updated[name] = now
    return alerts, updated
