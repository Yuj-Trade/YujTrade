import json
from datetime import UTC, datetime, timedelta

import aiosqlite

from domain.performance import ResolutionRecord
from trading.ledger import PaperLedger


def _ledger(tmp_path):
    return PaperLedger(tmp_path / "paper_ledger.db")


async def _count_rows(db_path, table):
    async with aiosqlite.connect(db_path) as connection:
        cursor = await connection.execute(f"SELECT COUNT(*) FROM {table}")
        row = await cursor.fetchone()
        return int(row[0])


async def _fetch_one(db_path, query, params=()):
    async with aiosqlite.connect(db_path) as connection:
        cursor = await connection.execute(query, params)
        return await cursor.fetchone()


async def _insert_position(db_path, symbol, side, quantity, entry_price):
    async with aiosqlite.connect(db_path) as connection:
        await connection.execute(
            "INSERT INTO positions(symbol, side, quantity, entry_price) VALUES (?, ?, ?, ?)",
            (symbol, side, quantity, entry_price),
        )
        await connection.commit()


async def test_duplicate_signal_id_is_rejected(tmp_path):
    ledger = _ledger(tmp_path)
    first = await ledger.append_order("sig-1", "BTC/USDT", "buy", 2.0)
    second = await ledger.append_order("sig-1", "BTC/USDT", "buy", 2.0)
    assert isinstance(first, int)
    assert second is None
    assert await _count_rows(tmp_path / "paper_ledger.db", "orders") == 1


async def test_concurrent_appends_of_distinct_ids_both_land(tmp_path):
    ledger = _ledger(tmp_path)
    results = []
    results.append(await ledger.append_order("sig-a", "BTC/USDT", "buy", 1.0))
    results.append(await ledger.append_order("sig-b", "ETH/USDT", "buy", 2.0))
    assert all(isinstance(order_id, int) for order_id in results)
    assert await _count_rows(tmp_path / "paper_ledger.db", "orders") == 2


async def test_equity_uses_mark_price_not_entry(tmp_path):
    ledger = _ledger(tmp_path)
    await ledger.initialize()
    await _insert_position(tmp_path / "paper_ledger.db", "BTC/USDT", "buy", 1.0, 100.0)
    positions = [
        {"id": 1, "symbol": "BTC/USDT", "side": "buy", "quantity": 1.0, "entry_price": 100.0}
    ]
    equity = await ledger.snapshot_equity(9000.0, positions, {"BTC/USDT": 110.0})
    assert equity == 9110.0
    stored = await _fetch_one(
        tmp_path / "paper_ledger.db", "SELECT equity, mark_prices FROM equity_snapshots"
    )
    assert stored[0] == 9110.0
    assert json.loads(stored[1]) == {"BTC/USDT": 110.0}


async def test_short_position_equity_uses_entry_collateral(tmp_path):
    ledger = _ledger(tmp_path)
    await ledger.initialize()
    await _insert_position(tmp_path / "paper_ledger.db", "BTC/USDT", "sell", 2.0, 100.0)
    positions = [
        {"id": 1, "symbol": "BTC/USDT", "side": "sell", "quantity": 2.0, "entry_price": 100.0}
    ]
    above = await ledger.snapshot_equity(9000.0, positions, {"BTC/USDT": 120.0})
    below = await ledger.snapshot_equity(9000.0, positions, {"BTC/USDT": 80.0})
    assert above == 9160.0
    assert below == 9240.0


async def test_missing_mark_price_values_position_at_entry_and_marks_stale(tmp_path):
    ledger = _ledger(tmp_path)
    await ledger.initialize()
    await _insert_position(tmp_path / "paper_ledger.db", "ETH/USDT", "buy", 5.0, 200.0)
    positions = [
        {"id": 1, "symbol": "ETH/USDT", "side": "buy", "quantity": 5.0, "entry_price": 200.0}
    ]
    equity = await ledger.snapshot_equity(9000.0, positions, {})
    assert equity == 10000.0
    stale = await _fetch_one(
        tmp_path / "paper_ledger.db", "SELECT stale FROM positions WHERE id = 1"
    )
    assert stale[0] == 1


def _resolution(signal_id):
    created = datetime(2026, 1, 1, tzinfo=UTC)
    return ResolutionRecord(
        signal_id=signal_id,
        symbol="BTC/USDT",
        timeframe="1h",
        side="buy",
        entry=100.0,
        stop=90.0,
        target=120.0,
        created_at=created,
        exit_at=created + timedelta(hours=2),
        exit_price=120.0,
        exit_reason="target",
        candles_used=3,
        resolver_version="test",
        entry_quote_volume=1000.0,
    )


async def test_hmm_state_source_recording_and_migration(tmp_path):
    db_path = tmp_path / "paper_ledger.db"
    ledger = _ledger(tmp_path)
    await ledger.initialize()
    assert (
        await ledger.record_resolution(_resolution("sig-entry"), "bear", hmm_state_source="entry")
        is True
    )
    row = await _fetch_one(
        db_path,
        "SELECT hmm_state, hmm_state_source FROM signal_resolutions WHERE signal_id = 'sig-entry'",
    )
    assert row == ("bear", "entry")

    async with aiosqlite.connect(db_path) as connection:
        await connection.execute("ALTER TABLE signal_resolutions DROP COLUMN hmm_state_source")
        await connection.commit()

    reopened = _ledger(tmp_path)
    await reopened.initialize()
    migrated = await _fetch_one(
        db_path,
        "SELECT hmm_state_source FROM signal_resolutions WHERE signal_id = 'sig-entry'",
    )
    assert migrated[0] == "resolution"
    assert await reopened.record_resolution(_resolution("sig-legacy"), None) is True
    legacy_row = await _fetch_one(
        db_path,
        "SELECT hmm_state, hmm_state_source FROM signal_resolutions WHERE signal_id = 'sig-legacy'",
    )
    assert legacy_row == (None, "legacy")
