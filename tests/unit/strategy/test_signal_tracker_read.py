import hashlib
import json
from datetime import UTC, datetime

from strategy.signal_tracker import SignalTracker


def _tracker_with_history(tmp_path):
    path = tmp_path / "signal_history.json"
    tracker = SignalTracker(storage_path=str(path), ttl_days=30, max_entries=5000)
    tracker.history = {
        "sig-old": {
            "outcome": True,
            "details": {
                "symbol": "ETH/USDT",
                "timeframe": "1d",
                "signal_type": "sell",
                "entry": 65000.0,
                "outcome_event": "expired",
                "outcome_event_at": "2026-01-01T00:00:00+00:00",
                "outcome_event_price": 64000.0,
            },
        },
        "sig-new": {
            "outcome": True,
            "details": {
                "symbol": "BTC/USDT",
                "timeframe": "1d",
                "signal_type": "buy",
                "entry": 65000.0,
                "outcome_event": "target",
                "outcome_event_at": "2026-02-01T00:00:00+00:00",
                "outcome_event_price": 70000.0,
            },
        },
        "sig-open": {
            "outcome": None,
            "details": {
                "symbol": "SOL/USDT",
                "timeframe": "1h",
                "signal_type": "buy",
                "entry": 100.0,
            },
        },
    }
    path.write_text(json.dumps(tracker.history), encoding="utf-8")
    return tracker, path


def test_recent_resolutions_sorted_limited_and_resolved_only(tmp_path):
    tracker, _path = _tracker_with_history(tmp_path)

    rows = tracker.recent_resolutions(10)

    assert [row.symbol for row in rows] == ["BTC/USDT", "ETH/USDT"]
    assert rows[0].kind == "target"
    assert rows[0].side == "buy"
    assert abs(rows[0].move_percent - 7.692307692307692) < 1e-9
    assert rows[1].kind == "expired"
    assert abs(rows[1].move_percent - 1.5384615384615385) < 1e-9

    limited = tracker.recent_resolutions(1)
    assert [row.symbol for row in limited] == ["BTC/USDT"]


def test_recent_resolutions_leaves_history_file_and_entries_untouched(tmp_path):
    tracker, path = _tracker_with_history(tmp_path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    before_keys = set(tracker.history)

    rows = tracker.recent_resolutions(10)

    assert len(rows) == 2
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    assert set(tracker.history) == before_keys


def test_recent_resolutions_timestamp_falls_back_to_created_at(tmp_path):
    tracker, _path = _tracker_with_history(tmp_path)
    tracker.history["sig-noeventtime"] = {
        "outcome": False,
        "details": {
            "symbol": "ADA/USDT",
            "timeframe": "1h",
            "signal_type": "buy",
            "entry": 0.0,
            "outcome_event": "stop",
            "outcome_event_price": 90.0,
            "created_at": "2026-03-01T00:00:00+00:00",
        },
    }

    rows = tracker.recent_resolutions(10)

    kinds = {row.kind: row for row in rows}
    assert kinds["stop"].timestamp == datetime(2026, 3, 1, tzinfo=UTC)
    assert kinds["stop"].move_percent is None
