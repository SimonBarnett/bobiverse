"""FR #11484: split bundled harvest lessons; dedupe main harvest-tip markers."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]

ON_MAIN_TIP = "<!-- harvest-tip:intake-in_e81fa3da7ed64bb6 -->"
ON_MAIN_LESSON = (
    "Windows PowerShell 5.1: multiline throw ( ... ) with a string containing # "
    "breaks parse (# starts comment); use single-line throw or -f format."
)
LESSON_B = "FR #11484 novel lesson B unique split-bundle receipt xyzzy."
LESSON_C = "FR #11484 novel lesson C unique split-bundle receipt plugh."


def _main_harvest_with_winps_tip() -> str:
    return (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + ON_MAIN_TIP
        + "\n"
        + f"- {ON_MAIN_LESSON}\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )


def test_fr11484_filter_drops_lesson_under_main_harvest_tip():
    kept = intake.filter_lessons_not_on_main_harvest_tip_markers(
        _main_harvest_with_winps_tip(),
        [ON_MAIN_LESSON, LESSON_B],
    )
    assert kept == [LESSON_B]


def test_fr11484_split_bundle_opens_one_pr_per_lesson_skips_main_dup(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = _main_harvest_with_winps_tip()
    body = (
        "Session summary:\nbundled promote\n\n"
        "Lessons:\n"
        f"- {ON_MAIN_LESSON}\n"
        f"- {LESSON_B}\n"
        f"- {LESSON_C}\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: bundled intake promote",
            "body": body,
            "source": {"skill_book": "harvest", "agent": "Invoke-BobiverseHarvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_fr11484bundle")
    assert rec["state"] == "filed"
    # one PR per novel lesson (on-main winps lesson dropped)
    assert len(filer.prs) == 2
    bodies = "\n".join(str(pr["body"]) for pr in filer.prs)
    assert LESSON_B in bodies
    assert LESSON_C in bodies
    assert rec.get("split_promote_urls")
    assert len(rec["split_promote_urls"]) == 1