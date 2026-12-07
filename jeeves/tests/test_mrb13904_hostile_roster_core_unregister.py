"""MRB #13904 hostile: roster CoreUnregisterChannels parity is job-mrb intake, not harvest.

Acceptance for FR #13914 / intake in_ens_43c20f7f535b (class PR #13911 FAIL-superseded).
"""
from __future__ import annotations

from pathlib import Path

import intake

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

ROSTER_PARITY_NEEDLE = (
    "pin `RosterEngine.cs` `CoreUnregisterChannels` against Python "
    "`is_core_unregister_refused` parity"
)
WRONG_BOOK_ANCHOR = "intake-in_ens_43c20f7f535b"
OPEN_TIP_LESSON = (
    "MRB roster FRs: pin RosterEngine.cs CoreUnregisterChannels against Python "
    "is_core_unregister_refused parity"
)


def test_mrb13904_intake_classifies_roster_parity_as_mrb_skill_playbook():
    assert intake.is_mrb_skill_playbook_lesson(OPEN_TIP_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(ROSTER_PARITY_NEEDLE)
    assert not intake.is_mrb_skill_playbook_lesson(
        "When is_core_unregister_refused returns true, unregister_cmd must refuse core channels."
    )


def test_mrb13904_harvest_book_has_no_roster_mrb_playbook():
    harvest = HARVEST.read_text(encoding="utf-8")
    assert not harvest.startswith("\ufeff")
    assert WRONG_BOOK_ANCHOR not in harvest
    assert ROSTER_PARITY_NEEDLE not in harvest
    assert "CoreUnregisterChannels" not in harvest


def test_mrb13904_job_mrb_owns_roster_parity_pin():
    mrb = JOB_MRB.read_text(encoding="utf-8")
    assert ROSTER_PARITY_NEEDLE in mrb
    assert WRONG_BOOK_ANCHOR in mrb