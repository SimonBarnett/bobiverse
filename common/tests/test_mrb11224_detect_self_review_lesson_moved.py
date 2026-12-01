"""MRB #11224 MOVED: harvest tip in_95db2ce9 folded into job-mrb stall playbook."""
from __future__ import annotations

from repo_layout import REPO, ROOT

SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_95db2ce9e80743a7 -->"
NEEDLE = (
    "pin `nick_is_row_author` on the idle `return []` path before treating an idle seat "
    "as an eligible reviewer"
)


def test_mrb11224_lesson_contiguous_in_job_mrb():
    text = SKILL.read_text(encoding="utf-8")
    start = text.index("**Stall detector vs offer path")
    window = text[start : start + 900]
    assert NEEDLE in window
    assert "harvest tips #11220 and #11224 MOVED" in window
    assert "#11217" in window
    assert "MRB #11219" in window


def test_mrb11224_wrong_book_harvest_tip_absent_on_main():
    h = HARVEST.read_text(encoding="utf-8")
    assert TIP not in h
    assert "_idle_blocked alone is not enough across multi-row cross-giveup" not in h
