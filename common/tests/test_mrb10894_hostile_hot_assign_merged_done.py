"""MRB #10894 orphan pin: twin harvest-tip anchor only (merged lesson -> #10897 / job-mrb)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TWIN_TIP = "harvest-tip:intake-in_062c62c65dde4107"
TWIN_NEEDLE = (
    "When MRB fold leaves twin harvest-tip anchors, "
    "FAIL needs restore PR plus count==1 hostile test before PASS."
)


def test_mrb10894_hostile_twin_harvest_anchor_pin_only():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text.count(TWIN_TIP) == 1
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TWIN_TIP) < eof
    assert TWIN_NEEDLE in text
    assert text.index(TWIN_NEEDLE) < eof
    # Hot-assign merged lesson MOVED to bobiverse-bob-job-mrb (#10897); must not duplicate in harvest.
    assert "harvest-tip:intake-in_377d947b4dcb4637" not in text