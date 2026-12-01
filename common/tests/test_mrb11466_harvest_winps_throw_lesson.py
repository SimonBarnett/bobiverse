"""MRB #11466: WinPS 5.1 multiline throw # parse lesson before harvest-lessons-eof."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_e81fa3da7ed64bb6 -->"


def test_mrb11466_winps_multiline_throw_lesson_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    pos = text.index(TIP)
    assert pos < eof
    window = text[pos : pos + 280]
    assert "multiline throw" in window
    assert "single-line throw or -f format" in window