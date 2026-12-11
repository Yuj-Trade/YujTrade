import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|passphrase)\s*[:=]\s*['\"]?[^\s'\"]+"
)


def test_compose_defines_only_the_bot_service_without_secrets():
    text = COMPOSE.read_text(encoding="utf-8")
    assert "bot:" in text
    assert "dockerfile: Dockerfile" in text
    assert "required: false" in text
    assert "restart: unless-stopped" in text
    for host_path in ("./runs:/app/runs", "./artifacts:/app/artifacts", "./logs:/app/logs"):
        assert host_path in text
    assert SECRET_ASSIGNMENT.search(text) is None
