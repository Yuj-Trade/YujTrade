import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _pinned_ruff_version():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dev_dependencies = data["project"]["optional-dependencies"]["dev"]
    for dependency in dev_dependencies:
        match = re.fullmatch(r"ruff==(.+)", dependency)
        if match:
            return match.group(1)
    raise AssertionError("ruff is not pinned in pyproject.toml")


def _precommit_ruff_rev():
    lines = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        if "ruff-pre-commit" in line:
            for following in lines[index + 1 : index + 4]:
                match = re.search(r"rev:\s*v?(.+)$", following.strip())
                if match:
                    return match.group(1)
            break
    raise AssertionError("ruff-pre-commit rev not found")


def test_ruff_version_pinned_in_pyproject_matches_precommit_rev():
    assert _pinned_ruff_version() == _precommit_ruff_rev()


def test_ci_still_runs_ruff_check_format_and_mypy_domain():
    ci_text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    run_commands = {
        stripped.removeprefix("run:").strip()
        for line in ci_text.splitlines()
        if (stripped := line.strip()).startswith("run:")
    }
    assert "ruff check ." in ci_text
    assert "ruff format --check ." in ci_text
    assert "mypy domain" in ci_text
    assert {"ruff check .", "ruff format --check .", "mypy domain"} <= run_commands
