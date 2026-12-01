"""MRB #11207: intake locked-bullet detector playbooks must not land in harvest SKILL.md."""
from __future__ import annotations

from pathlib import Path

import intake

HARVEST = (
    Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
)

FORBIDDEN = "Probe locked bullet regex alone for vision-only harvest false-positive"
VISION_ONLY_HARVEST = (
    "Before PASS on a harvest tip, quote bob/VISION.md LOCKED lines for drift."
)


def test_mrb11207_harvest_skill_has_no_locked_bullet_intake_playbook():
    text = HARVEST.read_text(encoding="utf-8")
    assert FORBIDDEN not in text


def test_fr11207_vision_only_harvest_not_locked_bullet_mrb_route():
    """Probe locked-bullet regex alone: vision LOCKED citations must not route to job-mrb."""
    assert not intake.is_mrb_skill_playbook_lesson(VISION_ONLY_HARVEST)
    assert intake.is_mrb_skill_playbook_lesson(
        "When diff vs main is thin, still pin LOCKED bullets in job-mrb hostile tests."
    )