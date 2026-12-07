"""FR #14000: held fr-digest child MRB lessons route to bobiverse-bob-job-mrb."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

HELD_FR_DIGEST_MRB_LESSON = (
    "On held fr-digest children: hostile-review the tip, post PASS @ head SHA, "
    "comment held-not-merged, skip merge_gate --merge, DONE PASS."
)
PRODUCT_LESSON = (
    "Cloud shop seats share worker github.token; omit .github/workflows on FR tips; "
    "pin exact bob-ear H2 in hostile tests not loose FR number grep."
)


def test_fr14000_detects_held_fr_digest_mrb_playbook():
    assert intake.is_mrb_skill_playbook_lesson(HELD_FR_DIGEST_MRB_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)


def test_fr14000_partition_held_fr_digest_line():
    keep, mrb, _fr = intake.partition_harvest_and_mrb_lessons(
        [PRODUCT_LESSON, HELD_FR_DIGEST_MRB_LESSON]
    )
    assert keep == [PRODUCT_LESSON]
    assert mrb == [HELD_FR_DIGEST_MRB_LESSON]


def test_fr14000_reroutes_pure_held_fr_digest_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: held fr-digest mrb closeout",
            "body": (
                "Session summary:\nheld digest MRB\n\n"
                f"Lessons:\n- {HELD_FR_DIGEST_MRB_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14000_pure")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths