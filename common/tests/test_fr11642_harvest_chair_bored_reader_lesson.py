"""FR #11642: chair bored_reader MRB lessons reroute off harvest; skip when on main."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MRB_SKILL = "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md"

BORED_READER_LESSON = (
    "Chair shop !bored must use bored_reader_try_lock() so offer_focus_top "
    "never blocks the IRC reader on git-claim.lock"
)

PRODUCT_LESSON = (
    "Cloud shop seats share worker github.token; omit .github/workflows on FR tips."
)


def test_fr11642_detects_chair_bored_reader_playbook():
    assert intake.is_mrb_skill_playbook_lesson(BORED_READER_LESSON)
    assert intake.is_mrb_skill_playbook_lesson(
        "Wrap _git_bored_chair paths in gitclaim.bored_reader_try_lock() (FR #11620)."
    )
    assert not intake.is_mrb_skill_playbook_lesson(PRODUCT_LESSON)


def test_fr11642_partition_bored_reader_line():
    keep, mrb, _fr = intake.partition_harvest_and_mrb_lessons(
        [PRODUCT_LESSON, BORED_READER_LESSON]
    )
    assert keep == [PRODUCT_LESSON]
    assert mrb == [BORED_READER_LESSON]


def test_fr11642_reroutes_bored_reader_lesson_to_job_mrb(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    filer.repo_files["common/scripts/gitclaim.py"] = "# thin\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: bored reader lock",
            "body": (
                "Session summary:\nMRB bored_reader\n\n"
                f"Lessons:\n- {BORED_READER_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
                "machine": "redqueen",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11642_route")
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-mrb"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-mrb):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MRB_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr11642_skips_bored_reader_when_anchor_on_main(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MRB_SKILL] = "# MRB\n\nThin.\n"
    filer.repo_files["common/scripts/gitclaim.py"] = (
        "def bored_reader_try_lock():\n    yield\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: bored reader lock (late harvest)",
            "body": (
                "Session summary:\npost-merge harvest\n\n"
                f"Lessons:\n- {BORED_READER_LESSON}\n"
            ),
            "source": {"skill_book": "harvest", "agent": "Invoke-BobiverseHarvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11642_skip")
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("lesson_count") == 0
    assert not filer.prs