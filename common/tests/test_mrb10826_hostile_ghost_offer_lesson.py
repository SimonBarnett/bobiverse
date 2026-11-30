"""MRB #10826: pin ghost-offer harvest lesson in harvest/SKILL.md."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Ghost offer loop: mirror !assign shop snapshot in offer_focus_top purge "
    "--- do not wait for NAMES refuse."
)


def test_mrb10826_hostile_ghost_offer_lesson_contiguous():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert NEEDLE in text
    assert "harvest-tip:intake-in_61ae08219be3457d" in text
    idx = text.index(NEEDLE)
    assert idx < text.index("<!-- harvest-lessons-eof -->")