"""MRB #11381: pin harvest lesson grep bobiverse-bob SKILL after tray doc FRs."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "<!-- harvest-tip:intake-in_5cd99d8e24334a97 -->"
NEEDLE = (
    "grep bobiverse-bob SKILL table for stale Agents/Plan tray CLI row"
)


def test_mrb11381_harvest_bob_skill_grep_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not SKILL.read_bytes().startswith(b"\xef\xbb\xbf")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 280]
    assert NEEDLE in window
    assert "in_233e08be21964678" not in window