"""MRB #13796: FR #11848 seat hook harvest lesson; MRB playbook MOVED to bobiverse-bob-job-mrb."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

TIP_HARVEST = "<!-- harvest-tip:intake-in_ens_2343e89441cb -->"
NEEDLE_HARVEST = (
    "When Machine BOBIVERSE_NO_UPDATE=1 breaks airc Update win fixtures, "
    "distinguish seat opt-out from tip regression"
)
FORBIDDEN_IN_HARVEST = "inspect.getsource anchor before the force-refresh merge block"

TIP_MOVED = "<!-- harvest-tip:intake-in_ens_bea43795f524 MOVED from harvest PR #13796 -->"
NEEDLE_MOVED = (
    "Pin resync enqueue reconcile with inspect.getsource anchor before the "
    "force-refresh merge block when offer-gap class #11390 fixes land in gitclaim."
)


def test_mrb13796_harvest_fr11848_update_hook_lesson_before_eof():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP_HARVEST) == 1
    start = text.index(TIP_HARVEST)
    assert start < eof
    window = text[start : start + max(500, len(NEEDLE_HARVEST) + 96)]
    assert NEEDLE_HARVEST in window
    assert "BOBIVERSE_UPDATE_TEST_HOOK=1" in window
    assert FORBIDDEN_IN_HARVEST not in text


def test_mrb13796_mrb_playbook_moved_to_job_mrb_skill():
    harvest = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP_MOVED not in harvest
    assert FORBIDDEN_IN_HARVEST not in harvest

    mrb = MRB_SKILL.read_text(encoding="utf-8")
    assert mrb.count(TIP_MOVED) == 1
    start = mrb.index(TIP_MOVED)
    window = mrb[start : start + max(400, len(NEEDLE_MOVED) + 64)]
    assert NEEDLE_MOVED in window