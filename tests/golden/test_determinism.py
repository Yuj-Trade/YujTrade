import asyncio
import hashlib
import importlib.util
from pathlib import Path

import pytest

pytestmark = pytest.mark.slow

ROOT = Path(__file__).resolve().parents[2]


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _isolated_warehouse_class(tmp_path, monkeypatch):
    from data.warehouse import IndicatorHistoryWarehouse

    target = tmp_path / "indicator_history.db"

    def factory(path="runs/indicator_history.db"):
        resolved = target.resolve()
        assert resolved.is_relative_to(tmp_path.resolve()), (
            "indicator history must stay under tmp_path"
        )
        return IndicatorHistoryWarehouse(resolved)

    monkeypatch.setattr("strategy.signal_generator.IndicatorHistoryWarehouse", factory)
    return target


def test_indicator_history_factory_stays_under_tmp_path(tmp_path, monkeypatch):
    import strategy.signal_generator as signal_generator_module
    from config.settings import ConfigManager

    configured = Path(
        str(ConfigManager().get("indicator_history_path", "runs/indicator_history.db"))
    )
    before = (configured.exists(), configured.stat().st_mtime_ns if configured.exists() else None)
    target = _isolated_warehouse_class(tmp_path, monkeypatch)
    warehouse = signal_generator_module.IndicatorHistoryWarehouse("runs/indicator_history.db")
    assert warehouse.path == target.resolve()
    asyncio.run(warehouse.write_many([("adx", "2026-01-01T00:00:00+00:00", 1.5)]))
    assert target.exists()
    assert asyncio.run(warehouse.read(["adx"])) == {"adx": [1.5]}
    after = (configured.exists(), configured.stat().st_mtime_ns if configured.exists() else None)
    assert after == before


def test_baselines_reproduce_byte_identical(tmp_path, monkeypatch):
    _isolated_warehouse_class(tmp_path, monkeypatch)
    signals_path = ROOT / "tests/golden/signals_baseline.json"
    backtest_path = ROOT / "tests/golden/backtest_baseline.json"
    assert signals_path.exists()
    assert backtest_path.exists()
    generated_signals = tmp_path / "signals_baseline.json"
    generated_backtest = tmp_path / "backtest_baseline.json"

    recorder = _load("golden_signal_recorder", "tests/golden/record_signals.py")
    signals = asyncio.run(recorder.record_signals_baseline(generated_signals))
    backtest = _load("golden_backtest_recorder", "scripts/record_backtest.py")
    report = backtest.record_backtest_baseline(generated_backtest)

    assert len(signals) >= 10
    assert report["trades_count"] >= 5
    assert all(report["per_timeframe"][tf]["signals_evaluated"] > 0 for tf in ("1h", "1d"))
    assert _sha256(generated_signals) == _sha256(signals_path)
    assert _sha256(generated_backtest) == _sha256(backtest_path)
    assert generated_signals.read_bytes() == signals_path.read_bytes()
    assert generated_backtest.read_bytes() == backtest_path.read_bytes()


def test_baseline_files_use_sorted_keys():
    import json

    for name in ("tests/golden/signals_baseline.json", "tests/golden/backtest_baseline.json"):
        raw = (ROOT / name).read_bytes()
        assert raw.endswith(b"\n")
        assert b"\r" not in raw
        payload = json.loads(raw.decode("utf-8"))
        canonical = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
        assert raw == canonical
