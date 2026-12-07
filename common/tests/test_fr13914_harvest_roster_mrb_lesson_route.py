"""FR #13914: roster CoreUnregisterChannels parity lessons route to job-mrb, not harvest."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

# Lesson opened on PR #13911 (in_ens_43c20f7f535b) before intake routed roster MRB pins.
HARVEST_WRONG_BOOK_LESSON = (
    "MRB roster FRs: pin RosterEngine.cs CoreUnregisterChannels against Python "
    "is_core_unregister_refused parity"
)
JOB_MRB_LESSON = (
    "pin `RosterEngine.cs` `CoreUnregisterChannels` against Python "
    "`is_core_unregister_refused` parity"
)
PRODUCT_UNREGISTER_LESSON = (
    "FR #4008: !unregister must refuse #bobiverse and #wonderland via "
    "registered_machines.is_core_unregister_refused without expanding harvest MRB playbooks."
)


def test_fr13914_detects_roster_mrb_playbook_lesson():
    assert intake.is_mrb_skill_playbook_lesson(HARVEST_WRONG_BOOK_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(JOB_MRB_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_UNREGISTER_LESSON)


def test_fr13914_reroutes_roster_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: roster parity probe",
            "body": f"Session summary:\nprobe\n\nLessons:\n- {HARVEST_WRONG_BOOK_LESSON}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_13914_route")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr13914_drop_new_roster_mrb_tip_block():
    main_md = (
        "# Harvest\n\n## Harvested lessons (intake)\n\n"
        f"{intake.HARVEST_LESSONS_EOF_MARKER}\n"
    )
    head_md = (
        main_md.replace(
            intake.HARVEST_LESSONS_EOF_MARKER,
            "<!-- harvest-tip:intake-in_ens_43c20f7f535b -->\n"
            f"- {HARVEST_WRONG_BOOK_LESSON}\n"
            f"{intake.HARVEST_LESSONS_EOF_MARKER}",
        )
    )
    out = intake.drop_new_mrb_playbook_harvest_tips(main_md, head_md)
    assert "in_ens_43c20f7f535b" not in out
    assert "RosterEngine.cs" not in out