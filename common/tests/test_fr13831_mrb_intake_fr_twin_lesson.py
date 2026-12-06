"""FR #13831: intake-FR / just-merged-MRB twin lessons route to job-mrb."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

LESSON_13826 = (
    "When an intake FR restates a defect fixed by a just-merged MRB tip, "
    "verify origin/main + twin FR skill: comment, close duplicate, "
    "DONE with the existing merged PR URL."
)

LESSON_11646 = (
    "When MRB follow-up PR fixes an FR nit, close the intake FR against "
    "the fixing PR---no second implementation PR"
)

VISION_ONLY = (
    "Update VISION.md acceptance: shop workers must never merge their own PR."
)


def test_fr13831_detects_intake_fr_twin_mrb_lessons():
    assert intake.is_mrb_skill_playbook_lesson(LESSON_13826)
    assert intake.is_mrb_skill_playbook_lesson(LESSON_11646)
    assert intake._harvest_tip_bullet_wrong_book(LESSON_13826, HARVEST_SKILL)
    assert intake._harvest_tip_bullet_wrong_book(LESSON_11646, HARVEST_SKILL)
    assert not intake.is_mrb_skill_playbook_lesson(VISION_ONLY)
    assert not intake._harvest_tip_bullet_wrong_book(VISION_ONLY, HARVEST_SKILL)


def test_fr13831_reroutes_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: intake FR twin after merged MRB tip",
            "body": (
                "Session summary:\nMRB #13815 PASS merged\n\n"
                f"Lessons:\n- {LESSON_13826}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_13831_route")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths