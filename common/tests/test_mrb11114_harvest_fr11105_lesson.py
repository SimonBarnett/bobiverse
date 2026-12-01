"""MRB #11114: FR #11105 harvest lesson must not contradict prior self-MRB ledger bullets."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "harvest-tip:intake-in_ens_daae90fd5a81"
NEEDLE = "FR #10999/#11100/#11105"
OVERLAY_DUP = (
    "non_chair_overlay require_missing_queue=False plus _missing_digest_overlay_blocked "
    "narrows false digest EXIT1 on overlay hosts"
)


def test_fr11105_ledger_lesson_contiguous_and_no_stale_uat_touch():
    text = SKILL.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert "keep UAT ledger self-touch" not in text
    idx = text.index(ANCHOR)
    window = text[idx : text.index("<!-- harvest-lessons-eof -->")]
    if OVERLAY_DUP in window:
        assert "<!-- harvest-tip:intake-in_e97550ec5ab54cb2 -->" in window


def test_merge_missing_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    needle = "merge_missing_harvest_tip_blocks(skill_file, main_md) before overlay_open_harvest_lesson_skill_md"
    assert needle in text
    assert text.index(needle) < text.index("<!-- harvest-lessons-eof -->")