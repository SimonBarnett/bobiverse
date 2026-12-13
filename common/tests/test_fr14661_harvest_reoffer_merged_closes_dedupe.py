"""FR #14661: intake must not open harvest tips for re-offered FR merged Closes twins.

Class of harvest-lesson PR #14660 FAIL-supersede: the lesson restates harvest L554 and
bobiverse-bob-job-fr Re-offered or already-covered FR digest bullets.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
JOB_FR_SKILL = "bob/.grok/skills/bobiverse-bob-job-fr/SKILL.md"

NEW_LESSON = (
    "Re-offered FR with merged Closes PR: verify gh pr view closingIssuesReferences "
    "then DONE that URL without re-implement"
)
HARVEST_MAIN_BULLET = (
    "Re-offered covered FR: re-ACK, verify gh pr closingIssuesReferences, "
    "DONE same PR URL; no second implement PR."
)
JOB_FR_DIGEST = (
    "**Re-offered or already-covered FR:** if an open or merged PR already `Closes` the FR "
    "(yours or another seat's), ACK, verify the Closes link and the claimed tests, and DONE "
    "with that PR URL every time it is re-offered. Never open a second implement PR."
)


def test_fr14661_filter_drops_twin_against_harvest_main_bullet():
    existing = f"# Harvest\n\n## Harvested lessons (intake)\n\n- {HARVEST_MAIN_BULLET}\n"
    assert intake.filter_new_lessons(existing, [NEW_LESSON]) == []


def test_fr14661_filter_drops_twin_against_job_fr_digest():
    existing = f"# FR job\n\n- {JOB_FR_DIGEST}\n"
    assert intake.filter_new_lessons(existing, [NEW_LESSON]) == []


def test_fr14661_title_stem_matches_closed_tip_title():
    closed = (
        "lesson(harvest): Re-offered FR with merged Closes PR: verify gh pr view "
        "closingIssuesRefe..."
    )
    incoming = (
        "lesson(harvest): Re-offered FR with merged Closes PR: verify gh pr view "
        "closingIssuesReferences then DONE"
    )
    assert intake.harvest_lesson_title_stems_match(closed, incoming)


def test_fr14661_intake_harvest_is_lesson_already_covered(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = (
        f"# Harvest\n\n## Harvested lessons (intake)\n\n- {HARVEST_MAIN_BULLET}\n"
    )
    filer.repo_files[JOB_FR_SKILL] = f"# FR\n\n- {JOB_FR_DIGEST}\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: re-offered FR merged Closes twin",
            "body": (
                "Session summary:\n"
                "MRB #14660 harvest tip FAIL-supersede restating re-offer DONE playbook\n\n"
                f"Lessons:\n- {NEW_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
                "seat": "flamingo-cursor1",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14661")
    assert rec["state"] == "lesson_already_covered"
    assert filer.prs == []


def test_fr14661_recent_closed_harvest_lesson_pr(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\n## Harvested lessons (intake)\n"
    created = datetime.now(timezone.utc) - timedelta(hours=1.0)
    filer.prs.append(
        {
            "repo": REPO,
            "number": 14660,
            "title": (
                "lesson(harvest): Re-offered FR with merged Closes PR: verify gh pr view "
                "closingIssuesRefe..."
            ),
            "body": f"Lessons:\n- {NEW_LESSON}\n",
            "labels": ["via-intake", "harvest-lesson"],
            "url": f"https://github.com/{REPO}/pull/14660",
            "closed": True,
            "createdAt": created.isoformat().replace("+00:00", "Z"),
        }
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: re-offered FR merged Closes again",
            "body": f"Session summary:\nreoffer\n\nLessons:\n- {NEW_LESSON}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
                "seat": "redqueen",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14661_closed")
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("url") == f"https://github.com/{REPO}/pull/14660"


def test_fr14661_unrelated_lesson_still_files(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = (
        f"# Harvest\n\n## Harvested lessons (intake)\n\n- {HARVEST_MAIN_BULLET}\n"
    )
    fresh = "Prefer D: job worktrees and write .bobiverse-seat right after worktree add"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: job worktree seat marker",
            "body": f"Session summary:\nFR work\n\nLessons:\n- {fresh}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
                "seat": "flamingo-cursor1",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_14661_fresh")
    assert rec["state"] == "filed"
    assert len(filer.prs) == 1