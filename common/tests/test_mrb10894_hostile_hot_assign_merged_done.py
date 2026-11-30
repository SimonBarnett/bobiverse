"""MRB #10894: pin hot-assign MERGED re-verify harvest tips; anchor count==1."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
MERGED_TIP = "harvest-tip:intake-in_377d947b4dcb4637"
TWIN_TIP = "harvest-tip:intake-in_062c62c65dde4107"
MERGED_NEEDLE = (
    "Before MRB DONE on a hot assign, gh pr view state=MERGED: "
    "skip merge gate, confirm sibling PASS board + issue closed, still ACK/DONE PASS @ head SHA."
)
TWIN_NEEDLE = (
    "When MRB fold leaves twin harvest-tip anchors, "
    "FAIL needs restore PR plus count==1 hostile test before PASS."
)


def test_mrb10894_hostile_hot_assign_merged_and_twin_anchor_pins():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    for tip in (MERGED_TIP, TWIN_TIP):
        assert text.count(tip) == 1, tip
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TWIN_TIP) < text.index(MERGED_TIP) < eof
    assert MERGED_NEEDLE in text
    assert TWIN_NEEDLE in text
    assert text.index(TWIN_NEEDLE) < eof
    assert text.index(MERGED_NEEDLE) < eof