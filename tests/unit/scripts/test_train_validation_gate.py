import asyncio
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from config.logger import logger
from config.settings import ConfigManager
from domain.validation_stats import validation_gate_decision
from modeling.artifacts import ArtifactRegistry, build_metadata
from modeling.model_manager import TrainingOutcome
from modeling.promotion import PromotionPolicy, evaluate_promotion

ROOT = Path(__file__).resolve().parents[3]


def _load_train_module(name="train_models_gate_under_test"):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "train_models.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class _Config:
    def __init__(self, values):
        self._values = values

    def get(self, key, default=None):
        return self._values.get(key, default)


class _Provider:
    def __init__(self, frame):
        self._frame = frame

    async def fetch_ohlcv_data(self, symbol, timeframe, limit=1000, bypass_cache=False):
        return self._frame.tail(limit)


class _ModelManager:
    def __init__(self, registry, outcome):
        self.artifacts = registry
        self._outcome = outcome
        self.calls = []

    async def train_model(
        self, model_type, symbol, timeframe, data, promote=True, warm_start=False, **kwargs
    ):
        self.calls.append({"promote": promote})
        return self._outcome


def _fixture(name="drift_stable_1h.csv"):
    return pd.read_csv(f"tests/fixtures/{name}", index_col=0, parse_dates=True)


def _registry_with_candidate(tmp_path, baseline_metrics, candidate_metrics, version="v2"):
    registry = ArtifactRegistry(tmp_path / "artifacts")
    source = tmp_path / "model.json"
    source.write_text('{"tree": 1}', encoding="utf-8")
    frame = pd.DataFrame(
        {"close": [1.0, 2.0, 3.0]},
        index=pd.date_range("2024-01-01", periods=3, tz="UTC"),
    )
    metadata = build_metadata(
        frame, ["close"], {"max_depth": 5}, baseline_metrics, source_files=[source]
    )
    registry.create_version("xgboost", "BTC/USDT", "1h", [source], metadata=metadata)
    candidate_source = tmp_path / "candidate.json"
    candidate_source.write_text('{"tree": 2}', encoding="utf-8")
    candidate_frame = pd.DataFrame(
        {"close": [4.0, 5.0, 6.0]},
        index=pd.date_range("2024-02-01", periods=3, tz="UTC"),
    )
    candidate_metadata = build_metadata(
        candidate_frame,
        ["close"],
        {"max_depth": 6},
        candidate_metrics,
        source_files=[candidate_source],
    )
    registry.create_version(
        "xgboost",
        "BTC/USDT",
        "1h",
        [candidate_source],
        metadata=candidate_metadata,
        version=version,
        update_current=False,
    )
    return registry


def _outcome():
    return TrainingOutcome(
        model_type="xgboost",
        symbol="BTC/USDT",
        timeframe="1h",
        version="v2",
        promoted=False,
        oos_metrics={"rmse": 9.0, "directional_accuracy": 0.62},
        artifact_path="artifacts/x",
    )


_BASELINE = {"rmse": 10.0, "directional_accuracy": 0.60}
_CANDIDATE = {"rmse": 9.0, "directional_accuracy": 0.62}


def _make_trainer(tmp_path, module, gate_values, rollback_guard=True):
    registry = _registry_with_candidate(tmp_path, _BASELINE, _CANDIDATE)
    manager = _ModelManager(registry, _outcome())
    values = {"drift_alpha": 0.05, "drift_min_window": 100, "drift_live_window": 300}
    values.update(gate_values)
    trainer = module.ModelTrainer(
        _Config(values),
        _Provider(_fixture()),
        manager,
        warm_start=False,
        rollback_guard=rollback_guard,
    )
    return trainer, manager, registry


class _GateConfigManager:
    DEFAULT_CONFIG = ConfigManager.DEFAULT_CONFIG
    values = {}

    def __init__(self):
        self._values = type(self).values

    def get(self, key, default=None):
        return self._values.get(key, default)


def _run_args():
    return SimpleNamespace(
        symbol="BTC/USDT",
        timeframe="1h",
        data=None,
        dry_run=False,
        warm_start=False,
        only_on_drift=False,
        no_rollback_guard=False,
        report=None,
        artifact_root=None,
    )


def _log_messages(level="ERROR"):
    messages = []
    handler_id = logger.add(lambda m: messages.append(str(m)), level=level)
    return handler_id, messages


def test_unknown_gate_mode_exits_2_before_setup(monkeypatch, _block_real_training_paths):
    module = _load_train_module("scripts.train_models")
    _GateConfigManager.values = {"validation_gate_mode": "bogus"}
    monkeypatch.setattr(module, "ConfigManager", _GateConfigManager)
    registry_calls = []
    monkeypatch.setattr(module, "ArtifactRegistry", lambda *a, **k: registry_calls.append((a, k)))
    handler_id, messages = _log_messages("ERROR")
    try:
        exit_code = asyncio.run(module._run(_run_args()))
    finally:
        logger.remove(handler_id)

    assert exit_code == 2
    assert _block_real_training_paths == []
    assert registry_calls == []
    joined = "".join(messages)
    assert "bogus" in joined
    assert "off" in joined and "shadow" in joined and "enforce" in joined


def test_enforce_gate_mode_exits_2_before_setup(monkeypatch, _block_real_training_paths):
    module = _load_train_module("scripts.train_models")
    _GateConfigManager.values = {"validation_gate_mode": "enforce"}
    monkeypatch.setattr(module, "ConfigManager", _GateConfigManager)
    registry_calls = []
    monkeypatch.setattr(module, "ArtifactRegistry", lambda *a, **k: registry_calls.append((a, k)))
    handler_id, messages = _log_messages("ERROR")
    try:
        exit_code = asyncio.run(module._run(_run_args()))
    finally:
        logger.remove(handler_id)

    assert exit_code == 2
    assert _block_real_training_paths == []
    assert registry_calls == []
    assert any(
        "validation_gate_mode=enforce is not supported: owner acceptance pending (ADR-0018)"
        in message
        for message in messages
    )


async def test_off_mode_decision_equals_default_call(tmp_path, allow_tmp_promotion):
    module = _load_train_module()
    trainer, _manager, _registry = _make_trainer(tmp_path, module, {"validation_gate_mode": "off"})

    entry = await trainer.train_and_save_model("BTC/USDT", "1h", "xgboost")

    expected = evaluate_promotion(
        _BASELINE, _CANDIDATE, PromotionPolicy.from_config(trainer.config)
    )
    assert entry["promoted"] is True
    assert entry["decision"] == expected.to_dict()


async def test_shadow_adds_only_validation_gate_entry(tmp_path, allow_tmp_promotion):
    module = _load_train_module()
    trainer, _manager, _registry = _make_trainer(
        tmp_path,
        module,
        {
            "validation_gate_mode": "shadow",
            "validation_gate_max_pbo": 0.4,
            "validation_gate_min_dsr": 0.9,
        },
    )

    entry = await trainer.train_and_save_model("BTC/USDT", "1h", "xgboost")

    expected = evaluate_promotion(
        _BASELINE, _CANDIDATE, PromotionPolicy.from_config(trainer.config)
    )
    assert entry["promoted"] is True
    assert set(entry["decision"]) == set(expected.to_dict()) | {"validation_gate"}
    for key, value in expected.to_dict().items():
        assert entry["decision"][key] == value
    assert entry["decision"]["validation_gate"] == validation_gate_decision(None, 0.4, 0.9)


async def test_guard_disabled_shadow_logs_gate_once(tmp_path, allow_tmp_promotion):
    module = _load_train_module()
    trainer, _manager, _registry = _make_trainer(
        tmp_path,
        module,
        {
            "validation_gate_mode": "shadow",
            "validation_gate_max_pbo": 0.4,
            "validation_gate_min_dsr": 0.9,
        },
        rollback_guard=False,
    )
    events = []
    handler_id = logger.add(lambda message: events.append(str(message)), level="INFO")
    try:
        entry = await trainer.train_and_save_model("BTC/USDT", "1h", "xgboost")
    finally:
        logger.remove(handler_id)

    expected_gate = validation_gate_decision(None, 0.4, 0.9)
    assert entry["promoted"] is True
    assert entry["reason"] == "guard_disabled"
    shadow_events = [event for event in events if "validation_gate_shadow:" in event]
    assert len(shadow_events) == 1
    assert f"decision={expected_gate['decision']}" in shadow_events[0]
    expected_reasons = ",".join(expected_gate["reasons"]) if expected_gate["reasons"] else "none"
    assert f"reasons={expected_reasons}" in shadow_events[0]
    assert entry["decision"]["validation_gate"] == expected_gate
