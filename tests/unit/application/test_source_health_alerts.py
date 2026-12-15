from datetime import UTC, datetime, timedelta

from application.source_health_alerts import evaluate_source_health_alerts

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def test_alerts_only_on_transitions():
    alerts, _ = evaluate_source_health_alerts(
        {"a": "healthy", "b": "degraded", "c": "healthy"},
        {"a": "healthy", "b": "degraded", "c": "degraded", "d": "degraded"},
        {},
        NOW,
    )

    assert alerts == ["Source c degraded"]


def test_recovery_alerts():
    alerts, updated = evaluate_source_health_alerts({"a": "degraded"}, {"a": "healthy"}, {}, NOW)

    assert alerts == ["Source a recovered"]
    assert updated["a"] == NOW


def test_minimum_interval_suppresses_repeat_alerts():
    last = {"a": NOW - timedelta(minutes=10)}
    alerts, updated = evaluate_source_health_alerts(
        {"a": "healthy"},
        {"a": "degraded"},
        last,
        NOW,
        min_interval_minutes=30,
    )
    assert alerts == []
    assert updated["a"] == last["a"]

    later = NOW + timedelta(minutes=25)
    alerts2, updated2 = evaluate_source_health_alerts(
        {"a": "healthy"},
        {"a": "degraded"},
        updated,
        later,
        min_interval_minutes=30,
    )
    assert alerts2 == ["Source a degraded"]
    assert updated2["a"] == later


def test_flag_off_means_no_alerts():
    last = {"a": NOW}
    alerts, updated = evaluate_source_health_alerts(
        {"a": "healthy"},
        {"a": "degraded"},
        last,
        NOW + timedelta(hours=2),
        enabled=False,
    )

    assert alerts == []
    assert updated == last
    assert updated is not last
