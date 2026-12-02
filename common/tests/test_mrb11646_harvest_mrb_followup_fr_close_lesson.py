"""MRB #11646: pin MRB follow-up FR close lesson (intake in_ens_315df22e82b5)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT_SKILL = Path(os.environ.get("BOB_MRB11646_SKILL", ""))
SKILL = (
    WT_SKILL
    if WT_SKILL.is_file()
    else ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_ens_315df22e82b5 -->"
NEEDLE = (
    "When MRB follow-up PR fixes an FR nit, close the intake FR against the fixing PR"
    "---no second implementation PR"
)


def test_mrb11646_followup_fr_close_lesson_contiguous():
    """Lesson lives in bobiverse-bob-job-mrb (MOVED from harvest #11646), not harvest SKILL."""
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert "no second implementation PR" in window
    assert "common/.grok/skills/harvest" in window