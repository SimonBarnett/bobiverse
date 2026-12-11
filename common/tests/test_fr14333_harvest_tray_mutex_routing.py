"""FR #14333: tray Global/Local mutex playbooks route to bobiverse-bob-troubleshooting."""
from __future__ import annotations

import subprocess
from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
TROUBLE_SKILL = "bob/.grok/skills/bobiverse-bob-troubleshooting/SKILL.md"
HARVEST_PS1 = ROOT / "scripts" / "Invoke-BobiverseHarvest.ps1"

LESSON = (
    "A Local\\ mutex is per logon session. One systray needs Global\\, and an existing "
    "Global mutex must not fall through to a new Local mutex."
)
SESSION = (
    "Shipped Global tray mutex and webhook verb docs in bobiverse PR 14330. "
    "Local mutex let an elevated host and a user host each paint a systray."
)


def test_fr14333_resolve_harvest_default_yields_troubleshooting_for_tray_mutex():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: FR #14330 Global tray mutex",
        body=f"Session summary:\n{SESSION}\n\nLessons:\n- {LESSON}\n",
    )
    assert book == "bobiverse-bob-troubleshooting"
    assert path == TROUBLE_SKILL


def test_fr14333_ensure_bobiverse_harvest_skill_pr_payload_routes_troubleshooting(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[TROUBLE_SKILL] = "# Troubleshooting\n\nIntro.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: tray mutex lesson",
            "body": f"Session summary:\n{SESSION}\n\nLessons:\n- {LESSON}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_fr14333")
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-troubleshooting):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert TROUBLE_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14333_generic_harvest_without_tray_mutex_stays_harvest():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: session",
        body="Lessons:\n- generic harvest process tip with no tray engine cue\n",
    )
    assert book == "harvest"
    assert path == HARVEST_SKILL


def test_fr14333_invoke_harvest_dryrun_infers_troubleshooting_for_tray_mutex():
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
            SESSION,
            "-Lesson",
            LESSON,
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