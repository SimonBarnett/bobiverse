"""FR #13644: skip harvest lesson tips that restate merged product FR acceptance."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]

# PR #13642 / intake in_ens_e2f340b4d83c after MRB #13638 merged FR #13485.
INCIDENT_LESSON = (
    "When schema-11 SQL caches stale rows, load_catalog_file must read "
    "builds-catalog.json before SQL so GET /bob/v1/builds reflects ops edits "
    "without restart"
)
INCIDENT_SUMMARY = (
    "MRB #13638 PASS: FR #13485 disk-first builds-catalog reload; 4 pytest green"
)

BUILD_MAIN_SNIPPET = '''\
def load_catalog_file(home: Path | str) -> list[BuildCatalogEntry]:
    """FR #13485: on-disk catalog wins when present so edits need no ircJeeves restart."""
    file_rows = _load_catalog_file_json(home)
'''

TEST_MAIN_SNIPPET = '"""FR #13485: GET /bob/v1/builds reflects on-disk builds-catalog.json when SQL is stale."""'


def _filer_with_13485_on_main() -> intake.FakeGitHubFiler:
    filer = intake.FakeGitHubFiler()
    filer.repo_files[intake.SKILL_BOOK_PATHS["harvest"]] = "# harvest\n"
    filer.repo_files["common/scripts/builds_catalog.py"] = BUILD_MAIN_SNIPPET
    filer.repo_files[
        "common/tests/test_fr13485_builds_catalog_file_reload.py"
    ] = TEST_MAIN_SNIPPET
    filer.issues.append(
        {
            "repo": REPO,
            "number": 13485,
            "title": "FR 13485",
            "body": "",
            "labels": [],
            "state": "closed",
            "url": f"https://github.com/{REPO}/issues/13485",
        }
    )
    return filer


def test_fr13644_detects_merged_product_fr_lesson():
    filer = _filer_with_13485_on_main()
    blob = f"{INCIDENT_SUMMARY}\n{INCIDENT_LESSON}"
    assert intake.harvest_lesson_restates_merged_product_fr(
        filer, REPO, INCIDENT_LESSON, blob
    )


def test_fr13644_intake_skips_incident_lesson(tmp_path: Path):
    filer = _filer_with_13485_on_main()
    body = (
        f"Session summary:\n{INCIDENT_SUMMARY}\n\n"
        f"Lessons:\n- {INCIDENT_LESSON}\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "lesson(harvest): builds catalog reload",
            "body": body,
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_ens_e2f340b4d83c"
    )
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("product_fr_on_main") is True
    assert filer.prs == []


def test_fr13644_wrong_book_bullet_for_builds_catalog_lesson():
    assert intake._harvest_tip_bullet_wrong_book(INCIDENT_LESSON, HARVEST_SKILL) is True


def test_fr13644_open_fr_does_not_skip():
    filer = _filer_with_13485_on_main()
    filer.issues[0]["state"] = "open"
    blob = f"{INCIDENT_SUMMARY}\n{INCIDENT_LESSON}"
    assert not intake.harvest_lesson_restates_merged_product_fr(
        filer, REPO, INCIDENT_LESSON, blob
    )