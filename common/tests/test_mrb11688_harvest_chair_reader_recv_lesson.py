"""MRB #11688: pin chair IRC reader recv harvest lesson (intake in_b8507b82cc984d06)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_b8507b82cc984d06 -->"
NEEDLE = "If the chair IRC reader leaves recv, close the socket and exit the process"


def test_mrb11688_chair_reader_recv_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(280, len(NEEDLE) + 80)]
    assert NEEDLE in window
    assert "live outbox" in window