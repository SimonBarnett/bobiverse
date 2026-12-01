"""MRB #11138: MRB diff-vs-main / LOCKED-pin playbook must not land in harvest SKILL.md."""
from __future__ import annotations

from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
)

FORBIDDEN = "MRB diff-vs-main shrinks; still pin any net-new LOCKED bullets"


def test_mrb11138_harvest_skill_has_no_mrb_diff_vs_main_playbook():
    text = HARVEST.read_text(encoding="utf-8")
    assert "Do not land a second copy of a harvest-lesson MRB playbook" in text
    assert FORBIDDEN not in text