"""MRB #11607: harvest intake in_79bb7a9dbccf4e52 lesson bullets stay contiguous before eof."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_79bb7a9dbccf4e52 -->"
NEEDLES = (
    "Tray seat paint PRs must run bob/tests/test_fr7147_tray_start_model.py before merge",
    "Already-merged MRB FIX tip: re-verify on stacked branch tip",
    "!bored means the seat is waiting. Re-send its open offer or accepted row. Never NAK !BORED.",
)


def test_mrb11607_harvest_lessons_contiguous_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    tip_i = text.index(TIP)
    assert tip_i < eof
    window = text[tip_i : tip_i + 600]
    for needle in NEEDLES:
        assert needle in window