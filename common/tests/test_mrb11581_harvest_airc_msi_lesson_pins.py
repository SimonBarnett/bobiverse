"""MRB #11581: pin airc MSI INSTALLDIR harvest lesson (intake in_701134c9eb7e4fae)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARVEST = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
JOB_MRB = ROOT.parent / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

TIP_AIRc = "<!-- harvest-tip:intake-in_701134c9eb7e4fae -->"
TIP_STICKY = "<!-- harvest-tip:intake-in_ens_7abfbcb73e60 -->"
NEEDLE_AIRc = "airc MSI INSTALLDIR follows the folder that contains the MSI"
STICKY_NEEDLE = "_clear_sticky_max_same_seat_offer"


def test_mrb11581_airc_lesson_before_harvest_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP_AIRc) == 1
    start = text.index(TIP_AIRc)
    assert start < eof
    window = text[start : start + 320]
    assert NEEDLE_AIRc in window
    assert "service-control helpers" in window


def test_mrb11581_sticky_lesson_not_in_harvest_skill():
    text = HARVEST.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    before_eof = text[:eof]
    assert TIP_STICKY not in before_eof
    assert STICKY_NEEDLE not in before_eof


def test_mrb11581_sticky_playbook_in_job_mrb():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP_STICKY) == 1
    idx = text.index(TIP_STICKY)
    window = text[idx : idx + 420]
    assert STICKY_NEEDLE in window
    assert "offer_focus_top" in window
    assert "Do not park under" in window