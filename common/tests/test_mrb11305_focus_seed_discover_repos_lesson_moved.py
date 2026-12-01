"""MRB #11305 MOVED: harvest tip in_b87370efa5d04b14 folded into job-mrb focus-seed playbook."""
from __future__ import annotations

from repo_layout import REPO, ROOT

SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_b87370efa5d04b14 -->"
NEEDLE = (
    "pin in the same test module that `discover_repos` unions `focus.repos` (FR #3146)"
)


def test_mrb11305_lesson_contiguous_in_job_mrb():
    text = SKILL.read_text(encoding="utf-8")
    start = text.index("**Focus seed MRB pins")
    window = text[start : start + 500]
    assert NEEDLE in window
    assert "harvest tip #11305 MOVED" in window
    assert "MRB #11303" in window


def test_mrb11305_wrong_book_harvest_tip_absent_on_main():
    h = HARVEST.read_text(encoding="utf-8")
    assert TIP not in h
    assert "Pin discover_repos union after ensure_default_medium_focus" not in h