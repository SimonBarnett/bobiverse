"""MRB #11124: lifecycle NoteActivity tip after #11121 landed c7bec17/d906605 on main."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_f74baea83ed24933 -->"
NEEDLE = (
    "When lifecycle composes push+hang, wire PUSH wakes to NoteActivity or "
    "45m stall false-positives after FR-B wires the child."
)


def test_mrb11124_lifecycle_noteactivity_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    assert NEEDLE in text
    assert NEEDLE in text[start : start + len(NEEDLE) + 80]