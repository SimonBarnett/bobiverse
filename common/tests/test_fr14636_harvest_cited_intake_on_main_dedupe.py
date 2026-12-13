"""FR #14636: skip harvest lessons when cited intake id is already on main."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
JOB_MRB = intake.SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]

LESSON_POST_MERGE_CHILD = (
    "**Post-merge MRB child PR (MRB #14540 / intake in_4a8563d5f61b42f7):** "
    "after the product PR merges, a child docs/mrb-N pin may still be DIRTY --- "
    "fold current `origin/main` keep-both on docs, re-run "
    "`jeeves/tests/test_fr14404_idle_seats_overlay_live_only.py` "
    "(and related FR #14404 pins), then PASS **held** (board + DONE, no merge) "
    "when a linked Depends-on digest issue still carries `hold` / `on-hold`. "
    "Do not park under `common/.grok/skills/harvest` "
    "(CAST IRON forbids harvest-lesson MRB playbooks there)."
)
LESSON_LATE_MERGE_SHORT = (
    "When PR merges before MRB finishes, post PASS board @ head SHA and "
    "DONE PASS without mrb_merge_gate merge path"
)
NOVEL_LESSON = (
    "FR #14636 unique net-new mrb lesson receipt xyzzy-plugh-not-on-main"
)


def _job_mrb_main_md() -> str:
    path = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
    return path.read_text(encoding="utf-8")


def test_fr14636_cited_intake_anchor_lookup():
    assert intake.harvest_tip_anchor_for_intake_id("in_4a8563d5f61b42f7") == (
        "intake-in_4a8563d5f61b42f7"
    )
    assert intake.cited_intake_ids_in_lesson(LESSON_POST_MERGE_CHILD) == [
        "in_4a8563d5f61b42f7"
    ]


def test_fr14636_filter_drops_cited_intake_and_late_merge_shorthand():
    main = _job_mrb_main_md()
    marker = intake.cited_intake_covered_tip_marker_for_lesson(
        main, LESSON_POST_MERGE_CHILD
    )
    assert marker.startswith("intake-in_4a8563d5f61b42f7")
    kept, cited = intake.filter_lessons_cited_intake_on_main(
        main, [LESSON_POST_MERGE_CHILD, LESSON_LATE_MERGE_SHORT, NOVEL_LESSON]
    )
    assert cited[0].startswith("intake-in_4a8563d5f61b42f7")
    assert LESSON_POST_MERGE_CHILD not in kept
    kept2, late = intake.filter_late_merged_mrb_lessons_by_main_tip_incidents(
        main, kept
    )
    assert late
    assert LESSON_LATE_MERGE_SHORT not in kept2
    assert kept2 == [NOVEL_LESSON]


def test_fr14636_intake_file_submission_lesson_already_covered(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[JOB_MRB] = _job_mrb_main_md()
    body = (
        "Session summary:\nMRB #14631 PASS: late-merge during seat review\n\n"
        "Lessons:\n"
        f"- {LESSON_POST_MERGE_CHILD}\n"
        f"- {LESSON_LATE_MERGE_SHORT}\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: mrb post-merge restatement",
            "body": body,
            "source": {
                "skill_book": "bobiverse-bob-job-mrb",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_fr14636class"
    )
    assert rec["state"] == "lesson_already_covered"
    assert not filer.prs