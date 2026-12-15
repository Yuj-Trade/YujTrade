from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

import pandas as pd
import pytest

from data.source_health import SourceHealthMonitor
from domain.telegram_read_models import (
    EventRow,
    ModelStatusRow,
    ResolutionRow,
    StudyStatus,
)
from modeling.artifacts import ArtifactRegistry, build_metadata
from services.telegram_read_adapters import (
    EventFeedAdapter,
    ModelStatusAdapter,
    OutcomeHistoryAdapter,
    SourceHealthAdapter,
    ValidationStatusAdapter,
)


def _create_version(registry, tmp_path, symbol, timeframe, model_type="xgboost", version="v1"):
    safe = symbol.replace("/", "_")
    source = tmp_path / f"model-{safe}-{timeframe}.json"
    source.write_text('{"tree": 1}', encoding="utf-8")
    frame = pd.DataFrame(
        {"close": [1.0, 2.0, 3.0]},
        index=pd.date_range("2024-01-01", periods=3, tz="UTC"),
    )
    metadata = build_metadata(
        frame,
        ["close"],
        {"max_depth": 5},
        {"rmse": 10.0, "directional_accuracy": 0.6},
        source_files=[source],
    )
    registry.create_version(
        model_type, symbol, timeframe, [source], metadata=metadata, version=version
    )
    return registry.model_dir(model_type, symbol, timeframe) / version


async def test_model_status_adapter_reports_valid_invalid_and_missing(tmp_path):
    registry = ArtifactRegistry(tmp_path / "artifacts")
    valid_dir = _create_version(registry, tmp_path, "BTC/USDT", "1h")
    invalid_dir = _create_version(registry, tmp_path, "ETH/USDT", "1h", version="v9")
    (invalid_dir / "model-ETH_USDT-1h.json").write_text('{"tree": 2}', encoding="utf-8")
    adapter = ModelStatusAdapter(
        registry,
        symbols=["BTC/USDT", "ETH/USDT"],
        timeframes=["1h"],
        model_types=("xgboost",),
    )

    rows = await adapter.statuses()

    by_symbol = {row.symbol: row for row in rows}
    assert by_symbol["BTC/USDT"].current_version == "v1"
    assert by_symbol["BTC/USDT"].versions == 1
    assert by_symbol["BTC/USDT"].verification == "valid"
    assert by_symbol["ETH/USDT"].verification == "invalid"
    missing = await ModelStatusAdapter(
        registry, symbols=["SOL/USDT"], timeframes=["1h"], model_types=("xgboost",)
    ).statuses()
    assert missing[0].current_version is None
    assert missing[0].versions == 0
    assert missing[0].verification == "missing"
    assert valid_dir.exists()


class _FakeTracker:
    def __init__(self, rows):
        self._rows = rows
        self.calls = []

    def recent_resolutions(self, limit):
        self.calls.append(limit)
        return list(self._rows[:limit])


async def test_outcome_adapter_delegates_to_tracker():
    row = ResolutionRow(
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        symbol="BTC/USDT",
        timeframe="1d",
        side="buy",
        kind="target",
        move_percent=7.69,
    )
    tracker = _FakeTracker([row])
    adapter = OutcomeHistoryAdapter(tracker)

    assert await adapter.recent(10) == [row]
    assert tracker.calls == [10]


class _FakeEventReader:
    def __init__(self):
        self.calls = []

    async def recent_events(self, limit, severity=None):
        self.calls.append((limit, severity))
        return [
            EventRow(
                severity=5,
                symbol="BTC",
                event_type="hack",
                direction="bearish",
                published_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        ]


class _FakeVeto:
    def snapshot(self):
        return {"BTC": "hack"}


async def test_event_feed_adapter_delegates_and_exposes_veto_map():
    reader = _FakeEventReader()
    adapter = EventFeedAdapter(reader, _FakeVeto())

    rows = await adapter.recent(5, severity=4)

    assert rows[0].symbol == "BTC"
    assert reader.calls == [(5, 4)]
    assert adapter.veto_map() == {"BTC": "hack"}


class _FakeRegistry:
    async def latest_study_summary(self):
        return StudyStatus(study_id="s1", trials=3, best_value=1.25, deflated_sharpe=None, pbo=None)


async def test_validation_adapter_delegates():
    adapter = ValidationStatusAdapter(_FakeRegistry())

    status = await adapter.latest()

    assert status.study_id == "s1"
    assert status.trials == 3
    assert status.best_value == 1.25


def test_source_health_adapter_maps_snapshot():
    monitor = SourceHealthMonitor()
    monitor.record_success("binance", latency_ms=12.0)
    for _ in range(10):
        monitor.record_failure("coingecko", "down")
    adapter = SourceHealthAdapter(monitor)

    assert adapter.snapshot() == {"binance": "healthy", "coingecko": "degraded"}


def test_domain_rows_are_frozen():
    row = ModelStatusRow(
        model_type="xgboost",
        symbol="BTC/USDT",
        timeframe="1h",
        current_version="v1",
        versions=1,
        verification="valid",
    )
    with pytest.raises(FrozenInstanceError):
        row.symbol = "ETH/USDT"
