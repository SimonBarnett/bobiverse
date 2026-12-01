"""Hostile pin for harvest lesson PR #11120 (FR #11105 ledger + FR #11074 route)."""

from __future__ import annotations

from pathlib import Path

_SKILL = (
    Path(__file__).resolve().parents[1]
    / ".grok"
    / "skills"
    / "harvest"
    / "SKILL.md"
)


def test_harvest_fr11105_lessons_final_ledger_touch_state():
    text = _SKILL.read_text(encoding="utf-8")
    assert "keep UAT ledger self-touch" not in text
    assert "drop all ledger-touch refusal in ``_ledger_blocks``" in text
    assert "FR #11105" in text
    assert (
        "is_mrb_skill_playbook_lesson routes to bobiverse-bob-job-mrb"
        in text
    )
    assert "harvest_promote_pending_fr waits for cited FR close" in text
    assert (
        "A !bored seat is a new idle process. Clear offered_to inside the ACK window"
        in text
    )