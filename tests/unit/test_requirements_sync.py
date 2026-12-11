import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = re.compile(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)")


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _pins(path: Path) -> dict[str, str]:
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = PIN.match(line.strip())
        if match:
            result[_canonical(match.group(1))] = match.group(2)
    return result


def test_direct_requirement_pins_match_the_lock():
    requirements = _pins(ROOT / "requirements.txt")
    lock = _pins(ROOT / "requirements.lock")
    assert requirements
    mismatched = {
        name: (version, lock.get(name))
        for name, version in requirements.items()
        if lock.get(name) != version
    }
    assert mismatched == {}


def test_every_lock_pin_has_a_hash():
    missing = []
    current = None
    has_hash = False
    for line in (ROOT / "requirements.lock").read_text(encoding="utf-8").splitlines():
        match = PIN.match(line)
        if match:
            if current is not None and not has_hash:
                missing.append(current)
            current = _canonical(match.group(1))
            has_hash = False
        elif "--hash=sha256:" in line:
            has_hash = True
    if current is not None and not has_hash:
        missing.append(current)
    assert missing == []
