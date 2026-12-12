"""FR #14501: dedupe held fr-digest MRB lessons already on bobiverse-bob-job-mrb."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

# PR #14500 / intake in_ens_09324e49f6e2 (FAIL-superseded duplicate of main tips).
DUPLICATE_HELD_LESSON = (
    "fr-digest parent still labeled hold => MRB PASS board + held comment, "
    "no mrb_merge_gate merge"
)


def test_fr14501_classifies_pr14500_lesson_as_held_fr_digest_mrb():
    assert intake._held_fr_digest_mrb_incident_lesson(DUPLICATE_HELD_LESSON)


def test_fr14501_main_job_mrb_covers_held_fr_digest_class():
    mrb_main = (ROOT / MRB_SKILL.replace("/", "\\")).read_text(encoding="utf-8")
    assert intake._job_mrb_covers_held_fr_digest_mrb_playbook(mrb_main)


def test_fr14501_skips_duplicate_held_fr_digest_lesson_pr(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    mrb_main = (ROOT / MRB_SKILL.replace("/", "\\")).read_text(encoding="utf-8")
    filer.repo_files[MRB_SKILL] = mrb_main
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: MRB #14497 PASS held",
            "body": (
                "Session summary:\nMRB #14497 PASS held\n\n"
                f"Lessons:\n- {DUPLICATE_HELD_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_ens_09324e49f6e2"
    )
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("held_fr_digest_mrb_on_job_mrb") is True
    assert not filer.prs


def test_fr14501_thin_job_mrb_still_files_held_fr_digest_lesson(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    held = (
        "On held fr-digest children: post PASS board, skip mrb_merge_gate --merge."
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: held digest",
            "body": f"Lessons:\n- {held}\n",
            "source": {"skill_book": "harvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_ens_fr14501thin")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"