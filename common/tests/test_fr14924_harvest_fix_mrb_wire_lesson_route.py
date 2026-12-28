"""FR #14924: FIX/MRB wire lessons route to bobiverse-bob-job-mrb, not harvest."""

from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]
MRB_SKILL = intake.SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]
JOB_MRB = Path(__file__).resolve().parents[2] / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
JOB_IRC = Path(__file__).resolve().parents[2] / "bob" / ".grok" / "skills" / "bobiverse-bob-job-irc" / "SKILL.md"

# Harvest tip in_bbda3ce87dbd40e8 (MRB #14923 FAIL-superseded wrong-book).
WIRE_LESSON = (
    "FIX after MRB FAIL: push corrections on assigned PR tip, confirm headRefOid "
    "matches worktree, run targeted pytest before DONE FIX"
)
PRODUCT_LESSON = (
    "Cloud shop seats share worker github.token; omit .github/workflows on FR tips."
)


def test_fr14924_classifier_matches_fix_mrb_wire_lesson():
    assert intake.is_mrb_skill_playbook_lesson(WIRE_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(
        "confirm headRefOid matches worktree before DONE FIX on the assigned tip"
    )
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)
    assert not intake.is_mrb_skill_playbook_lesson(
        "headRefOid is the PR tip SHA returned by gh pr view"
    )


def test_fr14924_partition_routes_wire_lesson_to_mrb():
    keep, mrb, _fr = intake.partition_harvest_and_mrb_lessons(
        [PRODUCT_LESSON, WIRE_LESSON]
    )
    assert keep == [PRODUCT_LESSON]
    assert mrb == [WIRE_LESSON]


def test_fr14924_resolve_routes_wire_lesson_to_job_mrb():
    tip_repo, book, path = intake.resolve_harvest_lesson_line_destination(
        WIRE_LESSON, caller_repo=REPO
    )
    assert tip_repo == REPO
    assert book == "bobiverse-bob-job-mrb"
    assert path == MRB_SKILL


def test_fr14924_intake_files_wire_lesson_job_mrb_not_harvest(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: FIX after MRB FAIL headRefOid DONE FIX",
            "body": (
                "Session summary:\nFIX seat on fr tip\n\n"
                f"Lessons:\n- {WIRE_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14924_pure")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14924_playbook_already_on_job_books_not_harvest_skill():
    """MRB #14923: lesson is duplicate; durable home is job-irc + job-mrb on main."""
    mrb = JOB_MRB.read_text(encoding="utf-8")
    irc = JOB_IRC.read_text(encoding="utf-8")
    harvest = Path(__file__).resolve().parents[2] / HARVEST_SKILL
    harvest_text = harvest.read_text(encoding="utf-8")
    assert "FR #5142" in irc or "FIX after MRB FAIL" in irc
    assert "headRefOid" in mrb and "DONE FIX" in mrb
    assert WIRE_LESSON not in harvest_text