"""MRB #11877: shop_listen / DefaultBobUrl lessons belong in product skills, not harvest."""
from __future__ import annotations

from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
JEEVES = ROOT / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves" / "SKILL.md"
TIP = (
    "When two intake receipts land the same harvest-agent-skills bullet, "
    "MRB FAIL-supersedes the later DIRTY tip"
)


def test_mrb11877_stamp_giveup_home_is_jeeves_not_harvest():
    j = JEEVES.read_text(encoding="utf-8")
    assert "stamp_giveup_seat_on_unaccepted" in j
    assert "Do not park under harvest/SKILL.md" in j
    h = HARVEST.read_text(encoding="utf-8")
    eof = h.index("<!-- harvest-lessons-eof -->")
    tip_region = h[:eof]
    assert "stamp_giveup_seat_on_unaccepted" not in tip_region


def test_mrb11877_fail_supersedes_tip_before_eof():
    h = HARVEST.read_text(encoding="utf-8")
    assert h.index(TIP) < h.index("<!-- harvest-lessons-eof -->")
    assert "Merge DefaultBobUrl changes only with LauncherFrCTests" not in h