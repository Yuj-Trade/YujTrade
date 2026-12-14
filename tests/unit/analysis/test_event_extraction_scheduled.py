import asyncio
import sqlite3
from types import SimpleNamespace

import pytest

import main as main_module
from analysis.event_extractor import extract_events_from_news
from config.logger import logger
from main import MainApp
from utils.scheduler_store import SchedulerStore


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _FakeFetcher:
    def __init__(self, items):
        self.items = items
        self.calls = []

    async def fetch_news(self, currencies, kind=None):
        self.calls.append((list(currencies), kind))
        return list(self.items)


class _StubClient:
    available = True
    model = "test-model"
    prompt_version = "v1"

    async def call_tool_async(self, system, user_text, tool):
        return {
            "events": [
                {
                    "source_id": "n1",
                    "asset": "BTC",
                    "event_type": "hack",
                    "direction": "bearish",
                    "severity": 5,
                    "confidence": 0.9,
                }
            ]
        }


async def test_extract_events_from_news_stores_events(tmp_path):
    fetcher = _FakeFetcher(
        [{"id": "n1", "title": "Exchange hacked", "published_at": "2026-01-01T10:00:00+03:30"}]
    )
    store_path = tmp_path / "llm_events.db"
    stored, fetched = await extract_events_from_news(
        _Config({}),
        _StubClient(),
        fetcher,
        store_path,
        ["BTC"],
        "news",
        ["BTC/USDT"],
    )
    assert (stored, fetched) == (1, 1)
    assert fetcher.calls == [(["BTC"], "news")]
    row = (
        sqlite3.connect(store_path)
        .execute("SELECT asset, published_at FROM market_events")
        .fetchone()
    )
    assert row == ("BTC", "2026-01-01T06:30:00+00:00")


async def test_extract_events_from_news_propagates_fetch_failure(tmp_path):
    class _FailingFetcher:
        async def fetch_news(self, currencies, kind=None):
            raise RuntimeError("down")

    with pytest.raises(RuntimeError, match="down"):
        await extract_events_from_news(
            _Config({}), _StubClient(), _FailingFetcher(), tmp_path / "events.db", ["BTC"]
        )


class _FakeSchedulerStore:
    def __init__(self):
        self.records = []

    async def is_due(self, job_name, now, interval_seconds):
        return True

    async def record(self, job_name, scheduled_at, started_at, finished_at, status, error=""):
        self.records.append((job_name, status, error))


def _loop_app(tmp_path, config_values):
    app = MainApp()
    app.scheduler_store = _FakeSchedulerStore()
    app.trading_service = SimpleNamespace(
        llm_client=object(),
        event_veto=SimpleNamespace(path=tmp_path / "llm_events.db"),
        market_data_provider=SimpleNamespace(news_fetcher=object()),
    )
    return app, _Config(config_values)


async def test_event_extraction_loop_returns_immediately_when_disabled(tmp_path):
    app, config = _loop_app(tmp_path, {"event_extraction_enabled": False, "llm_enabled": True})
    await asyncio.wait_for(app._event_extraction_loop(config), timeout=2)


async def test_event_extraction_loop_records_success(tmp_path, monkeypatch):
    app, config = _loop_app(
        tmp_path,
        {
            "event_extraction_enabled": True,
            "llm_enabled": True,
            "event_extraction_interval_minutes": 30,
            "event_extraction_currencies": ["BTC"],
        },
    )

    async def fake_extract(
        config_, client, fetcher, store_path, currencies, kind="news", symbols=None
    ):
        app.shutdown_event.set()
        return (2, 3)

    monkeypatch.setattr(main_module, "extract_events_from_news", fake_extract)
    await asyncio.wait_for(app._event_extraction_loop(config), timeout=5)
    assert app.scheduler_store.records == [("event_extraction", "success", "")]


async def test_event_extraction_loop_records_failure_and_continues(tmp_path, monkeypatch):
    app, config = _loop_app(
        tmp_path,
        {
            "event_extraction_enabled": True,
            "llm_enabled": True,
            "event_extraction_interval_minutes": 30,
            "event_extraction_currencies": ["BTC"],
        },
    )

    async def failing_extract(*args, **kwargs):
        app.shutdown_event.set()
        raise RuntimeError("boom")

    monkeypatch.setattr(main_module, "extract_events_from_news", failing_extract)
    await asyncio.wait_for(app._event_extraction_loop(config), timeout=5)
    assert app.scheduler_store.records == [("event_extraction", "failed", "boom")]


def _loop_app_real(tmp_path, config_values):
    app = MainApp()
    store_path = tmp_path / "scheduler.db"
    app.scheduler_store = SchedulerStore(store_path)
    app.trading_service = SimpleNamespace(
        llm_client=object(),
        event_veto=SimpleNamespace(path=tmp_path / "llm_events.db"),
        market_data_provider=SimpleNamespace(news_fetcher=object()),
    )
    return app, _Config(config_values), store_path


def _job_row(store_path):
    return (
        sqlite3.connect(store_path)
        .execute("SELECT status, error FROM job_runs WHERE job_name = 'event_extraction'")
        .fetchone()
    )


async def test_loop_returns_when_extraction_disabled(tmp_path, monkeypatch):
    app, config, store_path = _loop_app_real(
        tmp_path, {"event_extraction_enabled": False, "llm_enabled": True}
    )
    called = []

    async def fake_extract(*args, **kwargs):
        called.append(True)
        return (0, 0)

    monkeypatch.setattr(main_module, "extract_events_from_news", fake_extract)
    await asyncio.wait_for(app._event_extraction_loop(config), timeout=2)
    assert called == []
    assert not store_path.exists()


async def test_success_records_success_in_scheduler_store(tmp_path, monkeypatch):
    app, config, store_path = _loop_app_real(
        tmp_path,
        {
            "event_extraction_enabled": True,
            "llm_enabled": True,
            "event_extraction_interval_minutes": 30,
            "event_extraction_currencies": ["BTC"],
        },
    )

    async def fake_extract(*args, **kwargs):
        app.shutdown_event.set()
        return (1, 1)

    monkeypatch.setattr(main_module, "extract_events_from_news", fake_extract)
    await asyncio.wait_for(app._event_extraction_loop(config), timeout=5)
    assert _job_row(store_path) == ("success", "")


async def test_exception_records_failed_row_with_error_text(tmp_path, monkeypatch):
    app, config, store_path = _loop_app_real(
        tmp_path,
        {
            "event_extraction_enabled": True,
            "llm_enabled": True,
            "event_extraction_interval_minutes": 30,
            "event_extraction_currencies": ["BTC"],
        },
    )

    async def failing_extract(*args, **kwargs):
        app.shutdown_event.set()
        raise RuntimeError("x" * 600)

    monkeypatch.setattr(main_module, "extract_events_from_news", failing_extract)
    await asyncio.wait_for(app._event_extraction_loop(config), timeout=5)
    status, error = _job_row(store_path)
    assert status == "failed"
    assert error == "x" * 500


async def test_interval_below_five_is_clamped_and_logged(tmp_path, monkeypatch):
    app, config, store_path = _loop_app_real(
        tmp_path,
        {
            "event_extraction_enabled": True,
            "llm_enabled": True,
            "event_extraction_interval_minutes": 1,
            "event_extraction_currencies": ["BTC"],
        },
    )
    intervals = []
    real_is_due = app.scheduler_store.is_due

    async def recording_is_due(job_name, now, interval_seconds):
        intervals.append(interval_seconds)
        return await real_is_due(job_name, now, interval_seconds)

    app.scheduler_store.is_due = recording_is_due

    async def fake_extract(*args, **kwargs):
        app.shutdown_event.set()
        return (1, 1)

    monkeypatch.setattr(main_module, "extract_events_from_news", fake_extract)
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="WARNING")
    try:
        await asyncio.wait_for(app._event_extraction_loop(config), timeout=5)
    finally:
        logger.remove(handler_id)
    assert any("below the minimum 5" in event for event in events)
    assert intervals == [300.0]
    assert _job_row(store_path) == ("success", "")
