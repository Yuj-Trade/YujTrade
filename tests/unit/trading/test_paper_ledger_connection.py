from datetime import UTC, datetime

import aiosqlite
import pytest

from trading.ledger import PaperLedger
from utils.scheduler_store import SchedulerStore


async def _pragmas(connection_factory):
    connection = await connection_factory()
    try:
        journal_cursor = await connection.execute("PRAGMA journal_mode")
        journal_row = await journal_cursor.fetchone()
        timeout_cursor = await connection.execute("PRAGMA busy_timeout")
        timeout_row = await timeout_cursor.fetchone()
    finally:
        await connection.close()
    return str(journal_row[0]).lower(), int(timeout_row[0])


class _CreateCounter:
    def __init__(self, monkeypatch):
        self.count = 0
        original_execute = aiosqlite.Connection.execute
        original_executescript = aiosqlite.Connection.executescript
        counter = self

        async def counting_execute(connection, sql, parameters=None):
            if "create table" in str(sql).lower():
                counter.count += 1
            return await original_execute(connection, sql, parameters or ())

        async def counting_executescript(connection, script):
            if "create table" in str(script).lower():
                counter.count += 1
            return await original_executescript(connection, script)

        monkeypatch.setattr(aiosqlite.Connection, "execute", counting_execute)
        monkeypatch.setattr(aiosqlite.Connection, "executescript", counting_executescript)


@pytest.mark.xfail(strict=True, reason="G1: PaperLedger does not use WAL or a busy timeout")
async def test_paper_ledger_uses_wal_and_busy_timeout(tmp_path):
    ledger = PaperLedger(tmp_path / "ledger.db")
    await ledger.initialize()
    journal_mode, busy_timeout = await _pragmas(ledger._connect)
    assert journal_mode == "wal"
    assert busy_timeout == 30000


@pytest.mark.xfail(strict=True, reason="G1: PaperLedger reruns its schema on every connection")
async def test_paper_ledger_schema_runs_once(tmp_path, monkeypatch):
    ledger = PaperLedger(tmp_path / "ledger.db")
    counter = _CreateCounter(monkeypatch)
    await ledger.initialize()
    assert await ledger.has_order("sig-1") is False
    assert await ledger.has_order("sig-2") is False
    assert counter.count == 1


@pytest.mark.xfail(strict=True, reason="G1: SchedulerStore does not use WAL or a busy timeout")
async def test_scheduler_store_uses_wal_and_busy_timeout(tmp_path):
    store = SchedulerStore(tmp_path / "scheduler.db")
    now = datetime.now(UTC)
    await store.record("job", now, now, now, "success")
    journal_mode, busy_timeout = await _pragmas(store._connect)
    assert journal_mode == "wal"
    assert busy_timeout == 30000


@pytest.mark.xfail(strict=True, reason="G1: SchedulerStore reruns its schema on every connection")
async def test_scheduler_store_schema_runs_once(tmp_path, monkeypatch):
    store = SchedulerStore(tmp_path / "scheduler.db")
    counter = _CreateCounter(monkeypatch)
    await store.last_run("job")
    await store.last_run("other")
    assert counter.count == 1
