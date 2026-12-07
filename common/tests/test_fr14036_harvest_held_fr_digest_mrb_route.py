"""FR #14036: held fr-digest MRB lessons route to job-mrb, not harvest SKILL."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

HELD_FR_DIGEST_MRB_LESSON = (
    "On held fr-digest children: re-run targeted bob/dotnet/host pytest + "
    "SeatUserChecks exports on Windows, post PASS board @ head SHA, skip merge gate, "
    "DONE PASS without CI poll (FR #3948)."
)

UNHELD_PRODUCT_LESSON = (
    "An unheld fr-digest does not block Depends-on children when BOB-G1 ok-fr-digest."
)


def test_fr14036_detects_held_fr_digest_mrb_playbook():
    assert intake.is_mrb_skill_playbook_lesson(HELD_FR_DIGEST_MRB_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(UNHELD_PRODUCT_LESSON)


def test_fr14036_reroutes_held_fr_digest_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: held digest MRB closeout",
            "body": (
                "Session summary:\nMRB #13742 PASS\n\n"
                f"Lessons:\n- {HELD_FR_DIGEST_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_ens_ebfd588c9c1f")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14036_skips_when_job_mrb_already_covers_held_fr_digest(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    mrb_main = (ROOT / MRB_SKILL.replace("/", "\\")).read_text(encoding="utf-8")
    filer.repo_files[MRB_SKILL] = mrb_main
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: duplicate held digest MRB",
            "body": (
                "Session summary:\nlate harvest after #14033\n\n"
                f"Lessons:\n- {HELD_FR_DIGEST_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_911721b5b4704acc")
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("lesson_count") == 0
    assert not filer.prs