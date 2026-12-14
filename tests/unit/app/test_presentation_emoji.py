import ast
import unicodedata
from pathlib import Path

from app.profile_i18n import STRINGS

ROOT = Path(__file__).resolve().parents[3]

FROZEN_EMOJI_CODEPOINTS = {
    0x200D,
    0x2192,
    0x2212,
    0x2248,
    0x23F0,
    0x23F3,
    0x2696,
    0x2699,
    0x26A0,
    0x26A1,
    0x2705,
    0x274C,
    0x2796,
    0x27A1,
    0x2B1C,
    0xFE0F,
    0x1F30D,
    0x1F3AF,
    0x1F3E6,
    0x1F454,
    0x1F465,
    0x1F468,
    0x1F48E,
    0x1F4A8,
    0x1F4B0,
    0x1F4B5,
    0x1F4BB,
    0x1F4BC,
    0x1F4C5,
    0x1F4C8,
    0x1F4C9,
    0x1F4CA,
    0x1F4CF,
    0x1F4D6,
    0x1F504,
    0x1F510,
    0x1F525,
    0x1F52E,
    0x1F534,
    0x1F6D1,
    0x1F7E1,
    0x1F7E2,
    0x1F916,
    0x1F937,
    0x1F9E0,
}
FROZEN_EMOJI = {chr(codepoint) for codepoint in FROZEN_EMOJI_CODEPOINTS}
BOX_CODEPOINTS = {0x2514, 0x251C, 0x2550}


def _is_emoji(char):
    codepoint = ord(char)
    if codepoint >= 0x1F000:
        return True
    if 0x2600 <= codepoint <= 0x27BF:
        return True
    if codepoint in (0x203C, 0x2049, 0x2122, 0x2139, 0x2764, 0xFE0F, 0x200D):
        return True
    return unicodedata.category(char).startswith("S") and codepoint > 127


def _string_constants(node, qualname_stack=()):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            yield from _string_constants(child, (*qualname_stack, child.name))
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield from _string_constants(child, (*qualname_stack, child.name))
        else:
            if isinstance(child, ast.Constant) and isinstance(child.value, str):
                yield ".".join(qualname_stack), child.lineno, child.value
            yield from _string_constants(child, qualname_stack)


def _production_literals(root_name):
    for path in sorted((ROOT / root_name).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        relative = path.relative_to(ROOT).as_posix()
        for qualname, lineno, value in _string_constants(tree):
            yield relative, qualname, lineno, value


def test_every_emoji_is_in_the_frozen_s0_set():
    offenders = []
    for root_name in ("app", "application", "services", "trading"):
        for relative, _qualname, lineno, value in _production_literals(root_name):
            for char in value:
                if ord(char) in BOX_CODEPOINTS:
                    continue
                if _is_emoji(char) and char not in FROZEN_EMOJI:
                    offenders.append(f"{relative}:{lineno} U+{ord(char):04X} {char!r}")
    assert offenders == []


def test_box_drawing_characters_only_in_signal_card_builder():
    offenders = []
    found = []
    for root_name in ("app", "application", "services", "trading"):
        for relative, qualname, lineno, value in _production_literals(root_name):
            for char in value:
                if 0x2500 <= ord(char) <= 0x257F:
                    location = f"{relative}:{lineno} {qualname}"
                    found.append(location)
                    if not (
                        relative == "app/telegram_bot.py"
                        and qualname.endswith("format_signal_message")
                    ):
                        offenders.append(location)
    assert offenders == []
    assert found


def _has_persian_characters(value):
    return any(
        0x0600 <= ord(char) <= 0x06FF
        or 0xFB50 <= ord(char) <= 0xFDFF
        or 0xFE70 <= ord(char) <= 0xFEFF
        for char in value
    )


def test_outcome_and_learning_labels_have_no_persian_characters():
    offenders = []
    for relative in ("application/outcome_message.py", "application/learning_alerts.py"):
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
        for _qualname, lineno, value in _string_constants(tree):
            if _has_persian_characters(value):
                offenders.append(f"{relative}:{lineno}")
    assert offenders == []


def test_profile_strings_have_identical_en_and_fa_key_sets():
    assert set(STRINGS) == {"en", "fa"}
    assert set(STRINGS["en"]) == set(STRINGS["fa"])
