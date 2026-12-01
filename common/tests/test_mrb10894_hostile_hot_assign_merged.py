"""MRB #10894: hot-assign merged MRB lesson lives in bobiverse-bob-job-mrb not harvest."""
from __future__ import annotations

from repo_layout import REPO

SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
INTAKE = "in_377d947b4dcb4637"
NEEDLE = "Hot-assign MRB when PR merges mid-review"


def test_mrb10894_hot_assign_merged_lesson_contiguous_in_job_mrb():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    prior = "Conflict-fix MRB when PR already merged"
    start = text.index(prior)
    window = text[start : start + 2200]
    assert NEEDLE in window
    assert INTAKE in window
    assert "skip `mrb_merge_gate`" in window
    assert "DONE MRB" in window
    assert window.index(prior) < window.index(NEEDLE)


def test_mrb10894_not_in_harvest_skill():
    h = HARVEST.read_text(encoding="utf-8")
    assert INTAKE not in h
    assert "skip merge gate, confirm sibling PASS" not in h