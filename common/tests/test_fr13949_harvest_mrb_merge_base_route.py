"""FR #13949: merge-base / intake_gitjobs MRB playbooks route via Ensure-BobiverseHarvestSkillPr."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

MERGE_BASE_MRB_LESSON = (
    "Before PASS on intake.py FRs diff tip intake against merge-base main and "
    "FAIL when net deletions include intake_gitjobs or other main-only imports "
    "(class of #13941)."
)
PRODUCT_INTAKE_LESSON = (
    "When filing harvest on airc console auth policy, read mode from airc/VISION.md "
    "before promoting bullets that contradict control-only vs any-joined."
)


def test_fr13949_classifier_detects_merge_base_mrb_playbook():
    assert intake.is_mrb_skill_playbook_lesson(MERGE_BASE_MRB_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_INTAKE_LESSON)


def test_fr13949_ensure_reroutes_merge_base_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[MERGE_BASE_MRB_LESSON],
        summary="intake merge-base MRB playbook",
        filer=filer,
        intake_id="in_13949_ensure",
    )
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths
    assert MERGE_BASE_MRB_LESSON in pr["files"][0]["content"]


def test_fr13949_file_submission_ensure_agent_routes_merge_base(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: merge-base intake MRB",
            "body": (
                "Session summary:\nMRB playbook\n\n"
                f"Lessons:\n- {MERGE_BASE_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_13949_route")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths