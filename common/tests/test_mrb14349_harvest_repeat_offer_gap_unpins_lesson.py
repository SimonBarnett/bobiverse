"""MRB #14349: harvest repeat offer-gap UNPINS lesson (intake in_61ceb3a86bdf4964)."""
from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[2]
    / "common"
    / ".grok"
    / "skills"
    / "harvest"
    / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_61ceb3a86bdf4964 -->"
NEEDLE = (
    "repeat offer-gap FRs still need #N in _REQUIRE_MACHINE_ISSUE_UNPINS "
    "plus redqueen-cursor1 block regression on #14131"
)


def test_mrb14349_harvest_repeat_offer_gap_unpins_lesson():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    eof = text.index("<!-- harvest-lessons-eof -->")
    idx = text.index(TIP)
    assert idx < eof
    window = text[idx : idx + max(400, len(NEEDLE) + 80)]
    assert NEEDLE in window