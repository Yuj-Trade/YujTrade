import pytest

from config.settings import ConfigManager
from trading.event_veto import EventVetoService


def _service(tmp_path, mode):
    manager = ConfigManager(config_path=str(tmp_path / "config.json"))
    manager.set("event_veto_mode", mode)
    path = tmp_path / "llm_events.db"
    path.write_bytes(b"not a sqlite database")
    return EventVetoService(manager, symbols=["BTC/USDT"], path=path)


async def test_blocked_assets_raises_on_unreadable_store(tmp_path):
    service = _service(tmp_path, "enforce")
    with pytest.raises(RuntimeError, match="event veto read failed"):
        await service.blocked_assets()


async def test_blocked_assets_in_shadow_mode_returns_empty_on_failure(tmp_path):
    service = _service(tmp_path, "shadow")
    assert await service.blocked_assets() == {}


def _veto_service_with_rows(tmp_path, rows):
    import sqlite3

    from analysis.event_extractor import SCHEMA

    path = tmp_path / "llm_events.db"
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    for asset, event_type, published in rows:
        connection.execute(
            "INSERT INTO market_events(content_hash, source_id, asset, event_type, direction, "
            "severity, confidence, published_at, fetched_at, model, prompt_version) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"hash-{asset}-{event_type}",
                "src-1",
                asset,
                event_type,
                "bearish",
                5,
                0.9,
                published,
                "2026-01-01T00:00:00+00:00",
                "model",
                "v1",
            ),
        )
    connection.commit()
    connection.close()
    manager = ConfigManager(config_path=str(tmp_path / "config.json"))
    manager.set("event_veto_mode", "enforce")
    manager.set("event_veto_hours", 5)
    return EventVetoService(manager, symbols=["BTC/USDT", "ETH/USDT"], path=path)


async def test_blocked_assets_window_is_timezone_safe(tmp_path):
    service = _veto_service_with_rows(
        tmp_path,
        [
            ("BTC", "hack", "2026-01-01T10:00:00+03:30"),
            ("ETH", "exploit", "2026-01-01T08:30:00+00:00"),
        ],
    )
    from datetime import UTC, datetime

    blocked = await service.blocked_assets(now=datetime(2026, 1, 1, 13, 0, tzinfo=UTC))
    assert blocked == {"ETH": "exploit"}


async def test_store_normalizes_published_at_to_utc(tmp_path):
    import sqlite3

    from analysis.event_extractor import SCHEMA, EventExtractor
    from domain.event_schema import validate_event_payload

    path = tmp_path / "llm_events.db"
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    connection.commit()
    connection.close()
    extractor = EventExtractor(client=None, config=None, symbols=["BTC/USDT"], path=path)
    event = validate_event_payload(
        {
            "asset": "BTC",
            "event_type": "hack",
            "direction": "bearish",
            "severity": 5,
            "confidence": 0.9,
            "source_id": "src-1",
            "published_at": "2026-01-01T10:00:00+03:30",
            "content_hash": "hash-utc",
            "model": "model",
            "prompt_version": "v1",
        },
        ["BTC"],
    )
    assert event is not None
    assert await extractor._store(event) is True
    row = sqlite3.connect(path).execute("SELECT published_at FROM market_events").fetchone()
    assert row[0] == "2026-01-01T06:30:00+00:00"


async def test_blocked_assets_returns_empty_when_store_is_missing(tmp_path):
    manager = ConfigManager(config_path=str(tmp_path / "config.json"))
    manager.set("event_veto_mode", "enforce")
    service = EventVetoService(manager, symbols=["BTC/USDT"], path=tmp_path / "missing.db")
    assert await service.blocked_assets() == {}
