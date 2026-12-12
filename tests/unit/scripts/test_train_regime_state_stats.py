import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _load_train_regime():
    spec = importlib.util.spec_from_file_location(
        "train_regime_under_test", ROOT / "scripts" / "train_regime.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_state_stats_uses_only_entry_sourced_rows():
    module = _load_train_regime()
    rows = [
        {"hmm_state": "bear", "hmm_state_source": "entry", "exit_reason": "target"},
        {"hmm_state": "bear", "hmm_state_source": "entry", "exit_reason": "stop"},
        {"hmm_state": "bull", "hmm_state_source": "entry", "exit_reason": "target"},
        {"hmm_state": "bull", "hmm_state_source": "legacy", "exit_reason": "target"},
        {"hmm_state": "bear", "hmm_state_source": "resolution", "exit_reason": "target"},
        {"hmm_state": "", "hmm_state_source": "entry", "exit_reason": "target"},
    ]
    assert module._state_stats(rows) == {"bear": (1, 2), "bull": (1, 1)}
