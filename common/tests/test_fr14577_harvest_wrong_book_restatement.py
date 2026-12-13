"""FR #14608: skip harvest restatements of FR #14577 wrong-book pin playbook on main."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import REPO as REPO_ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]
ACCEPTANCE_TEST = "common/tests/test_fr14577_harvest_tip_14551_cleanup.py"

INCIDENT_LESSON = (
    "Before PASS harvest wrong-book FRs: pin forbidden needles absent from "
    "harvest SKILL and MOVED playbook present in job-mrb/jeeves-troubleshooting "
    "(test_fr14577 pattern)."
)
MOVED_PLAYBOOK_LESSON = (
    "Before PASS harvest wrong-book FRs: pin forbidden needles absent from "
    "harvest SKILL and MOVED playbook present in job-mrb only."
)
NOVEL_LESSON = (
    "When intake bundles Lessons from multiple owner repos, file_submission "
    "dispatches per line before twin gates."
)


def _acceptance_test_body() -> str:
    return (REPO_ROOT / ACCEPTANCE_TEST).read_text(encoding="utf-8-sig")


def _filer_with_fr14577_acceptance_on_main() -> intake.FakeGitHubFiler:
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# harvest\n"
    filer.repo_files[ACCEPTANCE_TEST] = _acceptance_test_body()
    return filer


def test_fr14608_detects_wrong_book_restatement():
    filer = _filer_with_fr14577_acceptance_on_main()
    assert intake.harvest_lesson_restates_merged_product_fr(
        filer, REPO, INCIDENT_LESSON, INCIDENT_LESSON
    )
    markers = intake.merged_product_fr_covered_tip_markers(
        filer, REPO, INCIDENT_LESSON, INCIDENT_LESSON
    )
    assert "product-fr-14577" in markers
    assert f"product-main:{ACCEPTANCE_TEST}" in markers


def test_fr14608_moved_playbook_wording_without_module_name():
    filer = _filer_with_fr14577_acceptance_on_main()
    assert intake._lesson_line_fr14577_wrong_book_restatement(MOVED_PLAYBOOK_LESSON)
    assert intake.harvest_lesson_restates_merged_product_fr(
        filer, REPO, MOVED_PLAYBOOK_LESSON, MOVED_PLAYBOOK_LESSON
    )


def test_fr14608_intake_skips_incident_lesson(tmp_path: Path):
    filer = _filer_with_fr14577_acceptance_on_main()
    body = f"Session summary:\nMRB replay\n\nLessons:\n- {INCIDENT_LESSON}\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "lesson(harvest): wrong-book pin replay",
            "body": body,
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_28c4128855f84288"
    )
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("product_fr_on_main") is True
    markers = rec.get("covered_tip_markers") or []
    assert "product-fr-14577" in markers
    assert filer.prs == []


def test_fr14608_ensure_skips_covered_restatement(tmp_path: Path):
    filer = _filer_with_fr14577_acceptance_on_main()
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[INCIDENT_LESSON],
        summary="wrong-book pin replay",
        filer=filer,
        intake_id="in_6c9023400109474d",
    )
    assert rec["state"] == "lesson_already_covered"
    assert not filer.prs


def test_fr14608_no_coverage_without_acceptance_module():
    filer = _filer_with_fr14577_acceptance_on_main()
    del filer.repo_files[ACCEPTANCE_TEST]
    assert not intake.harvest_lesson_restates_merged_product_fr(
        filer, REPO, INCIDENT_LESSON, INCIDENT_LESSON
    )


def test_fr14608_no_coverage_without_forbidden_harvest_declaration():
    filer = _filer_with_fr14577_acceptance_on_main()
    filer.repo_files[ACCEPTANCE_TEST] = '"""no declaration."""\n'
    assert not intake.harvest_lesson_restates_merged_product_fr(
        filer, REPO, INCIDENT_LESSON, INCIDENT_LESSON
    )


def test_fr14608_summary_test_fr14577_does_not_suppress_novel_line(tmp_path: Path):
    filer = _filer_with_fr14577_acceptance_on_main()
    summary = (
        "Session saw test_fr14577_harvest_tip_14551_cleanup green on main; "
        "unrelated replay"
    )
    body = f"Session summary:\n{summary}\n\nLessons:\n- {NOVEL_LESSON}\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "lesson(harvest): multi-repo dispatch",
            "body": body,
            "source": {"skill_book": "harvest", "agent": "Invoke-BobiverseHarvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_novel14608")
    assert rec["state"] != "lesson_already_covered"
    assert filer.prs


def test_fr14608_bundle_files_only_novel_lesson(tmp_path: Path):
    filer = _filer_with_fr14577_acceptance_on_main()
    body = (
        "Session summary:\nreplay\n\n"
        f"Lessons:\n- {INCIDENT_LESSON}\n- {NOVEL_LESSON}\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "lesson(harvest): mixed bundle",
            "body": body,
            "source": {"skill_book": "harvest", "agent": "Invoke-BobiverseHarvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_bundle14608")
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    body_text = str(pr.get("body") or "")
    assert NOVEL_LESSON in body_text
    assert INCIDENT_LESSON not in body_text