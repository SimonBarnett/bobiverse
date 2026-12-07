"""FR #13906: xAI weekly / tray pool playbooks route to bobiverse-bob-troubleshooting."""
from __future__ import annotations

import subprocess
from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
TROUBLE_SKILL = "bob/.grok/skills/bobiverse-bob-troubleshooting/SKILL.md"
HARVEST_PS1 = ROOT / "scripts" / "Invoke-BobiverseHarvest.ps1"

LESSON_CARRY = (
    "When grok usage --json times out, republish the last good weekly meter. "
    "Do not post grok-login-expired over a reading that is still inside the carry window, "
    "or the tray paints [stale]."
)

LESSON_AUTH = (
    "digest_xai_weekly null plus pool xai-weekly error=auth.json login is expired "
    "is a dead xAI refresh token."
)


def test_fr13906_resolve_carry_window_lesson_to_troubleshooting():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: MRB #13905 grok weekly timeout",
        body=f"Session summary:\nx\n\nLessons:\n- {LESSON_CARRY}\n",
    )
    assert book == "bobiverse-bob-troubleshooting"
    assert path == TROUBLE_SKILL


def test_fr13906_resolve_digest_xai_weekly_auth_to_troubleshooting():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: xAI weekly auth expired",
        body=f"Lessons:\n- {LESSON_AUTH}\n",
    )
    assert book == "bobiverse-bob-troubleshooting"
    assert path == TROUBLE_SKILL


def test_fr13906_generic_harvest_without_xai_tray_cue_stays_harvest():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: session",
        body="Lessons:\n- Invoke-BobiverseHarvest neutralizes Closes #N in harvest tip bodies.\n",
    )
    assert book == "harvest"
    assert path == HARVEST_SKILL


def test_fr13906_intake_lesson_pr_targets_troubleshooting_not_harvest(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[TROUBLE_SKILL] = "# Troubleshooting\n\nIntro.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: grok weekly carry window",
            "body": f"Session summary:\nweekly\n\nLessons:\n- {LESSON_CARRY}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_fr13906")
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-troubleshooting):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert TROUBLE_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr13906_wrong_book_filter_drops_xai_tray_from_harvest_bundle():
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n"
    filer.repo_files[TROUBLE_SKILL] = "# Troubleshooting\n"
    kept = intake.filter_harvest_wrong_book_lessons(
        filer,
        REPO,
        "harvest",
        HARVEST_SKILL,
        [LESSON_CARRY, "generic harvest process tip"],
    )
    assert LESSON_CARRY not in kept
    assert "generic harvest process tip" in kept


def test_fr13906_invoke_harvest_dryrun_infers_troubleshooting_book():
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HARVEST_PS1),
            "-Repo",
            REPO,
            "-Summary",
            "grok usage --json timeout carry window weekly tray",
            "-Lesson",
            LESSON_CARRY,
            "-DryRun",
            "-IntakeUrl",
            "http://127.0.0.1:9/bob/v1/intake",
        ],
        capture_output=True,
        text=True,
        timeout=90,
        cwd=str(ROOT),
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    assert "skill_book=bobiverse-bob-troubleshooting" in proc.stdout
    assert TROUBLE_SKILL.replace("/", "\\") in proc.stdout or TROUBLE_SKILL in proc.stdout