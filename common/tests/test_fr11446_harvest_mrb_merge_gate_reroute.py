"""FR #11446: mrb_merge_gate MRB playbooks reroute away from harvest at PR creation."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

MERGE_GATE_LESSON = (
    "mrb_merge_gate exit 2 no-pass-board: retry once after gh pr comment before DONE"
)
MERGE_GATE_AFTER_EXIT2 = (
    "After mrb_merge_gate exit 2, do not run gh pr merge --auto. "
    "A later exit 0 can still merge a phase-gated PR."
)
PRODUCT_LESSON = (
    "Cloud shop seats share worker github.token; omit .github/workflows on FR tips; "
    "pin exact bob-ear H2 in hostile tests not loose FR number grep."
)


def test_fr11446_detects_merge_gate_playbook_lessons():
    assert intake.is_mrb_skill_playbook_lesson(MERGE_GATE_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(MERGE_GATE_AFTER_EXIT2)
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)


def test_fr11446_partition_mrb_merge_gate_lines():
    keep, mrb, _fr = intake.partition_harvest_and_mrb_lessons(
        [PRODUCT_LESSON, MERGE_GATE_LESSON]
    )
    assert keep == [PRODUCT_LESSON]
    assert mrb == [MERGE_GATE_LESSON]


def test_fr11446_reroutes_pure_merge_gate_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: merge gate no-pass-board",
            "body": (
                "Session summary:\nMRB gate\n\n"
                f"Lessons:\n- {MERGE_GATE_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11446_pure")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr11446_mixed_product_and_merge_gate_opens_two_books(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: cloud github token",
            "body": (
                "Session summary:\nmixed lessons\n\n"
                f"Lessons:\n- {PRODUCT_LESSON}\n- {MERGE_GATE_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11446_mixed")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "harvest"
    rows = rec.get("lesson_results") or []
    assert len(rows) == 2
    assert {row["book"] for row in rows} == {"harvest", "bobiverse-bob-job-mrb"}
    harvest_pr = [p for p in filer.prs if HARVEST_SKILL in [f.get("path") for f in p.get("files") or []]]
    mrb_pr = [p for p in filer.prs if MRB_SKILL in [f.get("path") for f in p.get("files") or []]]
    assert len(harvest_pr) == 1
    assert len(mrb_pr) == 1
    harvest_md = harvest_pr[0]["files"][0]["content"]
    mrb_md = mrb_pr[0]["files"][0]["content"]
    assert PRODUCT_LESSON in harvest_md
    assert MERGE_GATE_LESSON not in harvest_md
    assert MERGE_GATE_LESSON in mrb_md


def test_fr11446_filter_drops_merge_gate_from_harvest_append():
    out = intake.filter_harvest_wrong_book_lessons(
        intake.FakeGitHubFiler(),
        REPO,
        "harvest",
        HARVEST_SKILL,
        [PRODUCT_LESSON, MERGE_GATE_LESSON],
    )
    assert out == [PRODUCT_LESSON]