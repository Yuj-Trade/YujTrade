import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _load_train_models_module():
    existing = sys.modules.get("scripts.train_models")
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(
        "scripts.train_models", ROOT / "scripts" / "train_models.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["scripts.train_models"] = module
    spec.loader.exec_module(module)
    return module


def _guarded(name, calls, original=None):
    def _guard(self, *args, **kwargs):
        if name == "ArtifactRegistry.promote_version":
            root = Path(getattr(self, "root", "")).resolve()
            if not str(root).startswith(str(ROOT.resolve())):
                return original(self, *args, **kwargs)
        calls.append(name)
        raise AssertionError("real training path reached from unit test")

    return _guard


@pytest.fixture(autouse=True)
def _block_real_training_paths(monkeypatch):
    from data.data_provider import MarketDataProvider
    from modeling.artifacts import ArtifactRegistry
    from modeling.model_manager import ModelManager

    train_module = _load_train_models_module()
    calls = []
    targets = [
        ("ModelManager.train_model", ModelManager, "train_model"),
        ("ModelTrainer.train_all_models", train_module.ModelTrainer, "train_all_models"),
        ("ModelTrainer.train_and_save_model", train_module.ModelTrainer, "train_and_save_model"),
        ("ModelTrainer.dry_run", train_module.ModelTrainer, "dry_run"),
        ("ArtifactRegistry.promote_version", ArtifactRegistry, "promote_version"),
        ("MarketDataProvider.fetch_ohlcv_data", MarketDataProvider, "fetch_ohlcv_data"),
    ]
    for name, owner, attribute in targets:
        monkeypatch.setattr(owner, attribute, _guarded(name, calls, getattr(owner, attribute)))
    return calls
