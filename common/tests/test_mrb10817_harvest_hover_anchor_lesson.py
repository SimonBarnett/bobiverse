"""MRB #10817 pin: harvest lesson for Get-BobTrayHover body-scoped AllowLiveFetch tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_bf37d1b3b9524c08 -->"
NEEDLE = (
    "Anchor Get-BobTrayHover with trailing brace; gate live fetch with "
    "-AllowLiveFetch regex on function body only"
)


def test_mrb10817_hover_anchor_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert TIP in text
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
