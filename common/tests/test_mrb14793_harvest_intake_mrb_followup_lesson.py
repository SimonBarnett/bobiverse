"""MRB #14793: pin intake-during-MRB duplicate mrb follow-up lesson in job-mrb book."""
from pathlib import Path

JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_f351679692064077 -->"
NEEDLE = (
    "Intake FRs filed during MRB can duplicate an already-merged mrb follow-up; "
    "verify origin/main before opening a second implement PR"
)


def test_mrb14793_intake_mrb_followup_lesson_before_eof():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    assert NEEDLE in text[start : start + max(400, len(NEEDLE) + 80)]
