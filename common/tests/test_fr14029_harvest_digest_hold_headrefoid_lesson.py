"""FR #14029: digest-hold + headRefOid + DONE shorthand routes to job-mrb."""

from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

DIGEST_HOLD_SHORTHAND = (
    "Digest hold blocks merge even with PASS; re-verify at live headRefOid before DONE."
)
HELD_FR_DIGEST_LONG = (
    "On held fr-digest children: hostile-review the tip, post PASS @ head SHA, "
    "comment held-not-merged, skip merge_gate --merge, DONE PASS."
)
PRODUCT_LESSON = (
    "Cloud shop seats share worker github.token; omit .github/workflows on FR tips."
)


def test_fr14029_detects_digest_hold_headrefoid_shorthand():
    assert intake.is_mrb_skill_playbook_lesson(DIGEST_HOLD_SHORTHAND)
    assert intake.is_mrb_skill_playbook_lesson(HELD_FR_DIGEST_LONG)
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(
        "unheld fr-digest uses ok-fr-digest (BOB-G1)"
    )


def test_fr14029_partition_digest_hold_shorthand_line():
    keep, mrb, _fr = intake.partition_harvest_and_mrb_lessons(
        [PRODUCT_LESSON, DIGEST_HOLD_SHORTHAND]
    )
    assert keep == [PRODUCT_LESSON]
    assert mrb == [DIGEST_HOLD_SHORTHAND]


def test_fr14029_reroutes_digest_hold_shorthand_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: digest hold headRefOid DONE",
            "body": (
                "Session summary:\nMRB held digest PASS\n\n"
                f"Lessons:\n- {DIGEST_HOLD_SHORTHAND}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14029_pure")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths