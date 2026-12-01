"""FR #11143: diff-vs-main / LOCKED bullet MRB lessons route to job-mrb."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

DIFF_MAIN_LOCKED_LESSON = (
    "After main absorbs most FR vision edits, MRB diff-vs-main shrinks; "
    "still pin any net-new LOCKED bullets"
)


def test_fr11143_detects_diff_vs_main_locked_mrb_lesson():
    assert intake.is_mrb_skill_playbook_lesson(DIFF_MAIN_LOCKED_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(
        "When diff vs main is thin after main merge, still pin LOCKED bullets in job-mrb."
    )
    assert not intake.is_mrb_skill_playbook_lesson(
        "MSI RunInstall: Copy-BobiverseVersion must honour -MsiProductVersion"
    )


def test_fr11143_reroutes_diff_vs_main_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: diff-vs-main LOCKED pin",
            "body": (
                "Session summary:\nMRB shrink after main\n\n"
                f"Lessons:\n- {DIFF_MAIN_LOCKED_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11143_route")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths