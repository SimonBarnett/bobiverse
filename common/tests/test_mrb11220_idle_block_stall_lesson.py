"""MRB #11220 MOVED: stall idle-block lesson lives in bobiverse-bob-job-mrb, not harvest."""
from __future__ import annotations

from repo_layout import REPO, ROOT

SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_4b23f5fffd0446f1 -->"
NEEDLE = (
    "stall_detectors._idle_blocked` must still call `nick_is_row_author` "
    "before idle-block checks"
)


def test_mrb11220_lesson_contiguous_in_job_mrb():
    text = SKILL.read_text(encoding="utf-8")
    start = text.index("**Stall detector vs offer path")
    window = text[start : start + 900]
    assert NEEDLE in window
    assert "FR #10999" in window
    assert "harvest tips #11220 and #11224 MOVED" in window
    assert "Do not park this playbook under `common/.grok/skills/harvest`" in window


def test_mrb11220_wrong_book_harvest_tip_absent_on_main():
    h = HARVEST.read_text(encoding="utf-8")
    assert TIP not in h
    assert "_mrb_idle_block_reason drops author blocks" not in h