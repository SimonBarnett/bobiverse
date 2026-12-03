"""MRB #12360: harvest CAST IRON line 267 routing lesson in job-mrb Harvested lessons only."""
from pathlib import Path

JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_5cbb5739455244e4 -->"
NEEDLE = "harvest SKILL line 267: do not land MRB playbooks in harvest book"


def test_mrb12360_routing_lesson_in_harvested_section():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count("<!-- harvest-lessons-eof -->") == 0
    harvested = text.index("## Harvested lessons")
    idx = text.index(TIP)
    assert idx > harvested
    window = text[idx : idx + max(320, len(NEEDLE) + 64)]
    assert NEEDLE in window
    assert "bobiverse-bob-job-mrb" in window