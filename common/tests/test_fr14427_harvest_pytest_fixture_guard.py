"""FR #14427: Ensure-BobiverseHarvestSkillPr must not file lesson tips from pytest fixtures."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
FIXTURE_LESSON = (
    "PYTEST-FIXTURE not a lesson: Invoke-BobiverseHarvest -OutboxDir defaults to "
    "LocalAppData Bobiverse harvest-outbox."
)
LEGACY_FIXTURE_LESSON = (
    "Invoke-BobiverseHarvest -OutboxDir defaults to LocalAppData Bobiverse harvest-outbox."
)
OPEN_TWIN_PR = {
    "repo": REPO,
    "number": 14425,
    "title": "lesson(harvest): FR #4176: harvest OutboxDir path must stay under LocalAppData",
    "body": f"Lessons:\n- {LEGACY_FIXTURE_LESSON}\n",
    "labels": ["via-intake", "harvest-lesson"],
    "url": f"https://github.com/{REPO}/pull/14425",
    "closed": False,
}


def test_fr14427_harvest_lesson_is_pytest_fixture_marker():
    assert intake.harvest_lesson_is_pytest_fixture(FIXTURE_LESSON)
    assert intake.harvest_lesson_is_pytest_fixture(LEGACY_FIXTURE_LESSON)
    assert not intake.harvest_lesson_is_pytest_fixture(
        "Drain must recreate empty outbox.txt after atomic move."
    )


def test_fr14427_intake_skips_ensure_fixture_lesson(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.prs = [OPEN_TWIN_PR]
    body = "Session summary:\nre-harvest\n\nLessons:\n- " + FIXTURE_LESSON + "\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: pytest fixture",
            "body": body,
            "source": {"skill_book": "harvest", "agent": "Ensure-BobiverseHarvestSkillPr"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_ens_fr14427a")
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("pytest_fixture") is True
    assert len(filer.prs) == 1
    assert filer.prs[0]["number"] == 14425


def test_fr14427_fixture_not_twin_linked_to_open_tip(tmp_path: Path):
    """Pytest fixture harvest must not lesson_already_covered via open PR #14425 twin."""
    filer = intake.FakeGitHubFiler()
    filer.prs = [OPEN_TWIN_PR]
    body = "Lessons:\n- " + LEGACY_FIXTURE_LESSON + "\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: legacy pytest fixture phrase",
            "body": body,
            "source": {"skill_book": "harvest", "agent": "Ensure-BobiverseHarvestSkillPr"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_ens_fr14427b")
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("pytest_fixture") is True
    assert rec.get("twin_of") is None
    assert len(filer.prs) == 1