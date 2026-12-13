"""MRB #14620 MOVED: post-merge child PR playbook lives in bobiverse-bob-job-mrb, not harvest."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = "Post-merge MRB child PR (MRB #14540"


def test_mrb14620_post_merge_child_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    start = text.index(NEEDLE)
    window = text[start : start + 420]
    assert "fold current `origin/main` keep-both on docs" in window
    assert "test_fr14404_idle_seats_overlay_live_only.py" in window
    assert "PASS **held**" in window
    assert "Depends-on digest" in window


def test_mrb14620_not_parked_under_harvest_skill():
    h = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE not in h
    assert "re-run FR14404 pins" not in h
