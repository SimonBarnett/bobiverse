"""FR #14322: pin cloud-seat via-intake AttributeError receipt lesson (MOVED from harvest #14322)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WT_FR = Path(os.environ.get("BOB_FR14322_SKILL", ""))
FR_SKILL = (
    WT_FR
    if WT_FR.is_file()
    else ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-fr" / "SKILL.md"
)
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_de2eec65d4ef -->"
NEEDLE = "Cloud-seat via-intake AttributeError receipt (FR #14322)"


def test_fr14322_cloud_seat_via_intake_lesson_contiguous():
    """Lesson lives in bobiverse-bob-job-fr (MOVED from harvest intake), not harvest SKILL."""
    text = FR_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 80)]
    assert "merged product PR URL" in window
    assert "never open a second implement tip" in window
    assert "common/.grok/skills/harvest/SKILL.md" in window


def test_fr14322_harvest_skill_lacks_cloud_seat_attributeerror_tip():
    """Duplicate harvest copy removed after MOVED to job-fr (FR #14322)."""
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert "via-intake AttributeError FR, gh issue view state" not in text