"""MRB #11121: net-new tips after dedupe vs #11118/#11119 main landings."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP_MRB_ROUTE = "<!-- harvest-tip:intake-in_c7bec17de0974daf -->"
NEEDLE_MRB_ROUTE = (
    "Ensure-BobiverseHarvestSkillPr: is_mrb_skill_playbook_lesson routes to "
    "bobiverse-bob-job-mrb; harvest_promote_pending_fr waits for cited FR close"
)

TIP_MUTEX = "<!-- harvest-tip:intake-in_d90660512d054e6e -->"
NEEDLE_MUTEX = (
    "Mutex(true,name,out createdNew) is the correct single-instance gate on Windows; "
    "same-process WaitOne(0) twins both pass."
)


def test_mrb11121_net_new_harvest_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for tip, needle in (
        (TIP_MRB_ROUTE, NEEDLE_MRB_ROUTE),
        (TIP_MUTEX, NEEDLE_MUTEX),
    ):
        assert tip in text
        assert needle in text
        start = text.index(tip)
        assert start < eof
        window = text[start : start + len(needle) + 120]
        assert needle in window
        assert text.count(needle) == 1