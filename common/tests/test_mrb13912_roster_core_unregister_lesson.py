"""MRB #13912: MOVED roster CoreUnregisterChannels parity tip to job-mrb (in_ens_43c20f7f535b)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_43c20f7f535b"
NEEDLE = "pin `RosterEngine.cs` `CoreUnregisterChannels` against Python `is_core_unregister_refused` parity"


def test_mrb13912_lesson_contiguous_in_job_mrb():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_43c20f7f535b") == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "product merge PR #13904" in window
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert start < eof


def test_mrb13912_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_43c20f7f535b" not in h
    assert NEEDLE not in h
