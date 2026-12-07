"""MRB #14018 MOVED: harvest tip in_ens_81e21ac3f43b belongs in jeeves-troubleshooting."""
from __future__ import annotations

from repo_layout import REPO, ROOT

TIP = "<!-- harvest-tip:intake-in_ens_81e21ac3f43b -->"
NEEDLE = (
    "pin only blocks in-flight offered_to; PickBest must skip Digest/hold (FR #14016)"
)
TROUBLE = ROOT / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves-troubleshooting" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"


def test_fr14018_lesson_contiguous_in_jeeves_troubleshooting():
    text = TROUBLE.read_text(encoding="utf-8")
    idx = text.index(TIP)
    window = text[idx : idx + 400]
    assert NEEDLE in window
    assert "harvest tip #14018 MOVED" not in window


def test_fr14018_wrong_book_harvest_tip_absent_on_main():
    h = HARVEST.read_text(encoding="utf-8")
    assert TIP not in h
    assert "offer-pins/Handed vs empty offered_to" not in h