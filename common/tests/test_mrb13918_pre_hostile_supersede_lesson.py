"""MRB #13918: MOVED pre-hostile closedByPullRequests supersede tip (in_ens_1acfdaaeac10)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_1acfdaaeac10"
NEEDLE = "gh issue view <n> --json closedByPullRequestsReferences"


def test_mrb13918_lesson_contiguous_in_job_mrb():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_1acfdaaeac10") == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "FAIL-supersede" in window
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert start < eof


def test_mrb13918_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_1acfdaaeac10" not in h
    assert NEEDLE not in h