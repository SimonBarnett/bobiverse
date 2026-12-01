"""MRB #11119: !bored fresh-seat lesson stays before harvest-lessons-eof."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_b9e0dfc3dc9f439f -->"
NEEDLE = (
    "A !bored seat is a new idle process. Clear offered_to inside the ACK window and "
    "offer the job again. Do not NAK !BORED busy for that pin."
)


def test_mrb11119_bored_fresh_seat_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    assert NEEDLE in text[text.index(TIP) : text.index(TIP) + len(NEEDLE) + 80]