"""MRB #13849: harvest-lesson must not park Cloud MRB playbooks (FR #13841 -> worker/job-mrb)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP_OFFER_GAP = "<!-- harvest-tip:intake-in_ens_d11dc2939a9b"
TIP_HANDED = "<!-- harvest-tip:intake-in_ens_17c67b43e67d"
NEEDLE_CLOUD_MRB = "Cloud MRB: prime_cloud_seat_config"
NEEDLE_OFFER_GAP = "twin-check #13811 class PR #13816"
NEEDLE_HANDED = "ReleaseHandedForDepartedNick skipping done keys"


def test_mrb13849_harvest_lacks_cloud_mrb_playbook():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE_CLOUD_MRB not in text
    assert "harvest-tip:intake-in_ens_e646f6bd2734" not in text


def test_mrb13849_harvest_kept_chair_lessons_contiguous():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP_OFFER_GAP in text
    assert TIP_HANDED in text
    start_gap = text.index(TIP_OFFER_GAP)
    window_gap = text[start_gap : start_gap + max(420, len(NEEDLE_OFFER_GAP) + 80)]
    assert NEEDLE_OFFER_GAP in window_gap
    start_handed = text.index(TIP_HANDED)
    window_handed = text[start_handed : start_handed + max(420, len(NEEDLE_HANDED) + 80)]
    assert NEEDLE_HANDED in window_handed