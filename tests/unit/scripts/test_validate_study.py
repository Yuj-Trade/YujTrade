import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "validate_study_under_test", ROOT / "scripts" / "validate_study.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_empty_study_returns_1_and_names_study(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    module = _load_module()
    args = SimpleNamespace(
        study="empty-study",
        registry=str(tmp_path / "trial_registry.db"),
        pbo_splits=0,
    )

    result = asyncio.run(module.run(args))

    assert result == 1
    assert "study empty-study has no recorded trials" in capsys.readouterr().out
    assert not (tmp_path / "runs").exists()
