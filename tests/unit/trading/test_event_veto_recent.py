import sqlite3
from types import SimpleNamespace

from analysis.event_extractor import SCHEMA
from trading.event_veto import EventVetoService


def _service(tmp_path):
    config = SimpleNamespace(get=lambda key, default=None: default)
    return EventVetoService(config, path=tmp_path / "llm_events.db")


def _insert(db_path, rows):
    connection = sqlite3.connect(db_path)
    connection.executescript(SCHEMA)
    connection.executemany(
        "INSERT INTO market_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    connection.commit()
    connection.close()


def _row(content_hash, asset, severity, published_at):
    return (
        content_hash,
        f"src-{content_hash}",
        asset,
        "hack",
        "bearish",
        severity,
        0.9,
        published_at,
        published_at,
        "model",
        "v1",
    )


async def test_recent_events_orders_newest_first(tmp_path):
    service = _service(tmp_path)
    _insert(
        service.path,
        [
            _row("h1", "ETH", 3, "2026-01-01T00:00:00+00:00"),
            _row("h2", "BTC", 5, "2026-02-01T00:00:00+00:00"),
        ],
    )

    rows = await service.recent_events(10)

    assert [row.symbol for row in rows] == ["BTC", "ETH"]
    assert rows[0].severity == 5
    assert rows[0].event_type == "hack"
    assert rows[0].direction == "bearish"


async def test_recent_events_filters_by_minimum_severity(tmp_path):
    service = _service(tmp_path)
    _insert(
        service.path,
        [
            _row("h1", "ETH", 2, "2026-01-01T00:00:00+00:00"),
            _row("h2", "BTC", 5, "2026-02-01T00:00:00+00:00"),
        ],
    )

    rows = await service.recent_events(10, severity=4)

    assert [row.symbol for row in rows] == ["BTC"]


async def test_recent_events_missing_file_returns_empty_without_creating(tmp_path):
    service = _service(tmp_path)

    assert await service.recent_events(10) == []
    assert not service.path.exists()
