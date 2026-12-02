"""MRB #11914 hostile: pin via-intake GIVEUP shop FR receipt handling lesson."""
from __future__ import annotations

from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "harvest-tip:intake-in_685f3f1cb4e54f55"
NEEDLE = (
    "via-intake shop FR receipts for seat GIVEUP: close NOT_PLANNED pointing at "
    "covering PR, DONE cite merge URL, no second implement PR"
)


def test_mrb11914_hostile_via_intake_giveup_receipt_lesson_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    idx = text.index(NEEDLE)
    assert text.index(ANCHOR) < idx < text.index("<!-- harvest-lessons-eof -->")
    assert "no second implement PR" in text[idx : idx + len(NEEDLE)]