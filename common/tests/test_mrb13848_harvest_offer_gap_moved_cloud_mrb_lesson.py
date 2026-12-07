"""MRB #13848: offer-gap harvest lesson + MOVED cloud MRB playbook (intake in_ens_e646f6bd2734)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

OFFER_TIP = "<!-- harvest-tip:intake-in_ens_d11dc2939a9b -->"
OFFER_NEEDLE = (
    "When intake files an offer-gap after merge, twin-check #13811 class PR #13816 on main"
)

MOVED_TIP = "<!-- harvest-tip:intake-in_ens_e646f6bd2734 -->"
MOVED_NEEDLE = "ensure_cloud_seat_job_worktree_base` before `prime_bobiverse_repo_clone_env"


def test_mrb13848_harvest_offer_gap_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(OFFER_TIP) == 1
    start = text.index(OFFER_TIP)
    window = text[start : start + max(280, len(OFFER_NEEDLE) + 48)]
    assert OFFER_NEEDLE in window


def test_mrb13848_moved_cloud_mrb_lesson_in_job_mrb_skill():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert MOVED_TIP in text
    assert text.count(MOVED_NEEDLE) == 1
    start = text.index(MOVED_TIP)
    window = text[start : start + max(520, len(MOVED_NEEDLE) + 96)]
    assert MOVED_NEEDLE in window
    assert "test_fr13841_cloud_mrb_install_fetch.py" in window


def test_mrb13848_harvest_skill_lacks_moved_cloud_mrb_tip():
    text = HARVEST.read_text(encoding="utf-8")
    assert MOVED_TIP not in text
    assert "prime_cloud_seat_config must pin BOB_JOB_WORKTREE_BASE" not in text