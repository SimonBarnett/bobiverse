"""MRB #10794: pin LLM stripped -LiteralPath harvest lesson in harvest/SKILL.md."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_3a187f3813ce423e -->"
NEEDLE = (
    "When LLM edits strip -LiteralPath paths, pin Start-Bob with "
    "find_bare_literalpath_hits + WinPS Parser::ParseFile"
)


def test_mrb10794_literalpath_lesson_contiguous_before_eof():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert TIP in text
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text