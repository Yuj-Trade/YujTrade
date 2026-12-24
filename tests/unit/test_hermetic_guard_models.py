from pathlib import Path
from uuid import uuid4

from config.settings import ConfigManager
from modeling.model_manager import ModelManager
from tests.support.runtime_guard import diff_snapshots, snapshot_tree


def test_model_manager_default_model_path_is_redirected_to_tmp(tmp_path):
    manager = ModelManager(object())

    assert manager.model_path == tmp_path / "models"
    assert manager.artifacts.root == tmp_path / "artifacts"


def test_config_model_path_default_is_redirected_to_tmp(tmp_path):
    assert ConfigManager.DEFAULT_CONFIG.get("model_path") == str(tmp_path / "models")


def test_guard_snapshot_detects_a_write_inside_repo_models():
    root = Path(__file__).resolve().parents[2]
    models_root = root / "models"
    probe = models_root / f".guard-probe-{uuid4().hex}.txt"
    models_root.mkdir(parents=True, exist_ok=True)
    before = snapshot_tree(models_root)
    try:
        probe.write_text("probe", encoding="utf-8")
        after = snapshot_tree(models_root)
        changes = diff_snapshots(before, after)
        assert changes["added"] == [probe.name]
        assert changes["modified"] == []
        assert changes["deleted"] == []
    finally:
        probe.unlink(missing_ok=True)
