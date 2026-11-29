"""FR #10475: tray HealEngine / watchdog playbooks route to bobiverse-bob-troubleshooting."""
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
    "TipForm HealEngine must compare tray-status.json age vs tray.alive freshness "
    "and refuse heartbeat mtime refresh while short/title is startup seed starting."
)


def test_fr10475_resolve_harvest_default_yields_troubleshooting_for_healengine():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: MRB #7516 HealEngine tray",
        body=f"Session summary:\nx\n\nLessons:\n- {LESSON}\n",
    )
    assert book == "bobiverse-bob-troubleshooting"
    assert path == TROUBLE_SKILL


def test_fr10475_resolve_tray_engine_dead_watchdog_cue():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: FR #10457 tray-engine dead",
        body=(
            "Lessons:\n"
            "- Transient engine exit during ForceNew must not file tray-engine dead intake.\n"
        ),
    )
    assert book == "bobiverse-bob-troubleshooting"
    assert path == TROUBLE_SKILL


def test_fr10475_generic_harvest_without_tray_cue_stays_harvest():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: session",
        body="Lessons:\n- generic harvest process tip with no tray engine cue\n",
    )
    assert book == "harvest"
    assert path == HARVEST_SKILL


def test_fr10475_intake_lesson_pr_targets_troubleshooting_not_harvest(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[TROUBLE_SKILL] = "# Troubleshooting\n\nIntro.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: FR #10457 tray watchdog",
            "body": f"Session summary:\nwatchdog\n\nLessons:\n- {LESSON}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_fr10475")
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-bob-troubleshooting):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert TROUBLE_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr10475_invoke_harvest_dryrun_infers_troubleshooting_book():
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
            "FR #10457 tray watchdog HealEngine engine.alive stale",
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