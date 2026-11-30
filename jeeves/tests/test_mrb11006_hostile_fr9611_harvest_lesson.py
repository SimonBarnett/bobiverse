"""MRB #11006 hostile: harvest lesson pins FR #9611 enrich before self-review stall detect."""
from __future__ import annotations

from repo_layout import ROOT

import stall_detectors as sd

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "When detect_self_review_deadlock fires false stalls on stale author_seats, "
    "enrich MRB rows and use _mrb_idle_block_reason like offer before idle-block checks."
)
ANCHOR = "harvest-tip:intake-in_ens_918f8c32f4c2"


def test_mrb11006_hostile_fr9611_harvest_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    eof = "<!-- harvest-lessons-eof -->"
    assert text.index(ANCHOR) < text.index(NEEDLE) < text.index(eof)
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")


def test_mrb11006_hostile_stall_detectors_stall_queue_doc_cites_fr9611():
    assert "FR #9611" in (sd._stall_queue_doc.__doc__ or "")