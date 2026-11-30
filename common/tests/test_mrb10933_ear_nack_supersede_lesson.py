"""MRB #10933 MOVED: ear-nack stacked on merged offer-gate lesson in bobiverse-bob-job-mrb."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"


def test_mrb10933_ear_nack_supersede_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    start = text.index("MRB tip stacks ear-nack on merged offer-gate (MRB #10923 / #10926 / FR #10921):")
    window = text[start : start + 420]
    assert "FAIL-supersede the duplicate tip" in window
    assert "re-verify pytest on origin/main" in window
    assert "Do not park this playbook under harvest/SKILL.md" in window


def test_mrb10933_lesson_not_in_harvest_book():
    h = HARVEST.read_text(encoding="utf-8")
    assert "ear-nack on already-merged offer-gate" not in h