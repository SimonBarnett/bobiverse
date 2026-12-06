"""FR #13821: route bob-ear FR-twin harvest lessons to job-fr dedupe."""
from __future__ import annotations

import subprocess
from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]
JOB_FR_SKILL = intake.SKILL_BOOK_PATHS["bobiverse-bob-job-fr"]
HARVEST_PS1 = ROOT / "scripts" / "Invoke-BobiverseHarvest.ps1"

# Class of harvest tip #13817 (MRB FAIL-superseded): restates job-fr Twin/already-fixed.
INCIDENT_LESSON = (
    "When an intake FR restates bob-ear seat work already merged without Closes, "
    "verify main + HostChecks/pytest pins then DONE with the merged PR URL and "
    "close the issue by hand."
)
INCIDENT_SUMMARY = (
    "FR #13590 was an intake twin: drain-wait already merged in PR #13614; "
    "verified test_seats_drain_wait on main, closed open issue."
)

JOB_FR_COVERED = """# bobiverse bob - FR job

## Twin / already-fixed FRs (FR #751 / #905 harvest)

Older open FRs that **restate a defect already fixed** on main must **not** be re-implemented:

4. **DONE** with that **existing merged PR URL** (or the open PR that already `Closes` this issue).
"""


def _job_fr_on_main_filer() -> intake.FakeGitHubFiler:
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# harvest\n"
    filer.repo_files[JOB_FR_SKILL] = JOB_FR_COVERED
    return filer


def test_fr13821_detects_fr_twin_process_routing_lesson():
    assert intake.is_fr_process_routing_lesson(INCIDENT_LESSON)
    assert not intake.is_fr_process_routing_lesson(
        "Invoke-BobiverseHarvest -OutboxDir defaults to LocalAppData Bobiverse harvest-outbox."
    )


def test_fr13821_partition_moves_fr_line_out_of_harvest():
    keep, mrb, fr = intake.partition_harvest_and_mrb_lessons(
        [INCIDENT_LESSON, "Brand-new outbox path playbook for FR #13821 only."]
    )
    assert fr == [INCIDENT_LESSON]
    assert mrb == []
    assert keep == ["Brand-new outbox path playbook for FR #13821 only."]


def test_fr13821_reroutes_pure_fr_twin_lesson_to_job_fr_when_uncovered(tmp_path: Path):
    """When job-fr lacks twin gates, file lesson(bobiverse-bob-job-fr) not harvest."""
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# harvest\n"
    filer.repo_files[JOB_FR_SKILL] = "# FR job\n\nThin stub without twin section.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "lesson(harvest): intake FR twin bob-ear merged without Closes",
            "body": (
                f"Session summary:\n{INCIDENT_SUMMARY}\n\n"
                f"Lessons:\n- {INCIDENT_LESSON}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_13821_pure_fr"
    )
    assert rec["state"] == "filed"
    assert rec.get("skill_book") == "bobiverse-bob-job-fr"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-job-fr):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert JOB_FR_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr13821_intake_skips_incident_lesson(tmp_path: Path):
    filer = _job_fr_on_main_filer()
    body = (
        f"Session summary:\n{INCIDENT_SUMMARY}\n\n"
        f"Lessons:\n- {INCIDENT_LESSON}\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "lesson(harvest): intake FR twin bob-ear merged without Closes",
            "body": body,
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_4e8f29939ab74cf0"
    )
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("fr_process_on_main") is True
    assert filer.prs == []


def test_fr13821_wrong_book_bullet_for_fr_twin_lesson():
    harvest_path = (
        intake.SKILL_BOOK_PATHS.get("harvest")
        or "common/.grok/skills/harvest/SKILL.md"
    )
    assert intake._harvest_tip_bullet_wrong_book(INCIDENT_LESSON, harvest_path) is True


def _run_harvest(*extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HARVEST_PS1),
            "-Repo",
            REPO,
            *extra,
            "-IntakeUrl",
            "http://127.0.0.1:9/bob/v1/intake",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(ROOT),
    )


def test_fr13821_harvest_script_skips_fr_twin_client_side(tmp_path: Path):
    r = _run_harvest(
        "-Summary",
        INCIDENT_SUMMARY,
        "-Lesson",
        INCIDENT_LESSON,
        "-OutboxDir",
        str(tmp_path / "harvest-outbox"),
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SKIPPED harvest FR-twin job-fr loop" in r.stdout
    assert "HARVESTED" not in r.stdout
    assert "QUEUED" not in r.stdout