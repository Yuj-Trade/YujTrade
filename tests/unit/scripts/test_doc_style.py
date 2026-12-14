import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MOJIBAKE_MARKERS = ("â€", "Ã", "Â")
ADR_STATUS_PREFIXES = ("accepted", "proposed")


def _doc_files():
    files = [ROOT / "README.md", ROOT / "CLAUDE.md"]
    files.extend(sorted((ROOT / "docs").rglob("*.md")))
    return files


def test_every_adr_has_an_accepted_or_proposed_status():
    adr_files = sorted((ROOT / "docs" / "adr").glob("ADR-*.md"))
    assert adr_files
    offenders = []
    for path in adr_files:
        status_lines = [
            line.removeprefix("Status:").strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("Status:")
        ]
        if not status_lines or not any(
            value.startswith(ADR_STATUS_PREFIXES) for value in status_lines
        ):
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_no_mojibake_markers_in_repository_docs():
    offenders = []
    for path in _doc_files():
        text = path.read_text(encoding="utf-8")
        for marker in MOJIBAKE_MARKERS:
            if marker in text:
                offenders.append(f"{path.relative_to(ROOT)}: {marker!r}")
    assert offenders == []


def test_every_relative_markdown_link_resolves():
    link_pattern = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
    offenders = []
    for path in _doc_files():
        text = path.read_text(encoding="utf-8")
        for match in link_pattern.finditer(text):
            target = match.group(1).strip()
            if target.startswith("<") and target.endswith(">"):
                target = target[1:-1]
            target = target.split()[0] if target.split() else ""
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = target.split("#", 1)[0]
            if not target:
                continue
            if not (path.parent / target).exists():
                offenders.append(f"{path.relative_to(ROOT)}: {match.group(1)}")
    assert offenders == []
