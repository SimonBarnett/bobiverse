"""FR #14750: standalone mrb_merge harvest lessons route to bobiverse-bob-job-mrb."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]
MRB_SKILL = intake.SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]

SHORTHAND_LESSON = "Depends-on parent hold blocks mrb_merge"
GATE_LESSON = "Depends-on parent with label hold blocks mrb_merge_gate"
PRODUCT_LESSON = (
    "Cloud shop seats share worker github.token; omit .github/workflows on FR tips."
)


def test_fr14750_classifier_matches_mrb_merge_shorthand():
    assert intake.is_mrb_skill_playbook_lesson(SHORTHAND_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(GATE_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(
        "MRB: digest parent hold blocks mrb_merge until unhold"
    )
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(
        "mrb_merge_on_green ledger keeps DONE PASS rows until merge"
    )
    assert not intake.is_mrb_skill_playbook_lesson(
        "finalize_mrb_merged_done clears chair queue after merge"
    )


def test_fr14750_resolve_routes_shorthand_to_job_mrb():
    tip_repo, book, path = intake.resolve_harvest_lesson_line_destination(
        SHORTHAND_LESSON, caller_repo=REPO
    )
    assert tip_repo == REPO
    assert book == "bobiverse-bob-job-mrb"
    assert path == MRB_SKILL


def test_fr14750_pure_shorthand_lesson_files_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: depends-on hold mrb_merge",
            "body": f"Session summary:\nhold\n\nLessons:\n- {SHORTHAND_LESSON}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14750_pure")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14750_mixed_product_and_shorthand_splits_books(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: mixed mrb_merge shorthand",
            "body": (
                "Session summary:\nmixed\n\n"
                f"Lessons:\n- {PRODUCT_LESSON}\n- {SHORTHAND_LESSON}\n"
            ),
            "source": {"skill_book": "harvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14750_mix")
    assert rec["state"] == "filed"
    rows = rec.get("lesson_results") or []
    assert len(rows) == 2
    books = {row["book"] for row in rows}
    assert books == {"harvest", "bobiverse-bob-job-mrb"}
    harvest_pr = [
        p
        for p in filer.prs
        if HARVEST_SKILL in [f.get("path") for f in p.get("files") or []]
    ]
    mrb_pr = [
        p
        for p in filer.prs
        if MRB_SKILL in [f.get("path") for f in p.get("files") or []]
    ]
    assert len(harvest_pr) == 1
    assert len(mrb_pr) == 1
    assert SHORTHAND_LESSON in mrb_pr[0]["files"][0]["content"]