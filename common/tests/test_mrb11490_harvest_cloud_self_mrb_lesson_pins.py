"""MRB #11490: pin cloud same-instance self-MRB GIVEUP lesson in job-mrb Harvested lessons."""
from pathlib import Path

JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_ens_24dde3b5a31b -->"
NEEDLE = "GIVEUP self-MRB even when the chair offers it"


def test_mrb11490_cloud_self_mrb_lesson_in_harvested_section():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count("<!-- harvest-lessons-eof -->") == 0
    idx = text.index(TIP)
    harvested = text.index("## Harvested lessons")
    assert idx > harvested
    assert harvested < text.index("## Skill / markdown diff hygiene")
    window = text[idx : idx + max(400, len(NEEDLE) + 80)]
    assert NEEDLE in window
    assert "FR #10999" in window