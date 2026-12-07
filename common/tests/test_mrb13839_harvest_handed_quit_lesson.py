"""MRB #13839: pin harvest lesson Handed set stale after ACK then QUIT (intake in_ens_0d118e9bbc21)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_0d118e9bbc21 -->"
NEEDLE = (
    "stuck Handed set plus offer-pins.json left after ACK then QUIT"
)


def test_mrb13839_handed_quit_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(320, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "chair process restarts" in window