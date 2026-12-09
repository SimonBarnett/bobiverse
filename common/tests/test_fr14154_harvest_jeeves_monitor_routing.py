"""FR #14154: harvest default routes jeeves monitor playbooks to bobiverse-jeeves-monitor."""
from __future__ import annotations

import subprocess
from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
MONITOR_SKILL = "jeeves/.grok/skills/bobiverse-jeeves-monitor/SKILL.md"
ROOT = Path(__file__).resolve().parents[2]
HARVEST_PS1 = ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"

LESSON_14153 = (
    "When actions/checkout ref=sha lacks origin/main, monitor blob probes must "
    "fall back to HEAD: like test_fr_front_door_downloads."
)
SUMMARY_14152 = (
    "MRB #14152 PASS: monitor_tip_sync HEAD fallback for GHA shallow checkout "
    "+ ValidateSet wire"
)


def test_fr14154_monitor_blob_lesson_routes_to_jeeves_monitor():
    body = f"Session summary:\n{SUMMARY_14152}\n\nLessons:\n- {LESSON_14153}\n"
    book = intake.infer_skill_book_from_text(body=body)
    assert book == "bobiverse-jeeves-monitor"
    soft = intake.infer_soft_harvest_override(body=body)
    assert soft == "bobiverse-jeeves-monitor"
    resolved, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: monitor GHA checkout lesson",
        body=body,
        repo=REPO,
    )
    assert resolved == "bobiverse-jeeves-monitor"
    assert path == MONITOR_SKILL


def test_fr14154_tools_monitor_path_cue():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: FR #9049",
        body="Lessons:\n- New jeeves/tools/monitor/*.py must join ValidateSet same PR\n",
        repo=REPO,
    )
    assert book == "bobiverse-jeeves-monitor"
    assert path == MONITOR_SKILL


def test_fr14154_generic_harvest_without_monitor_cue_stays_harvest():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: session",
        body="Lessons:\n- generic harvest process tip with no monitor tooling cue\n",
        repo=REPO,
    )
    assert book == "harvest"
    assert path == HARVEST_SKILL


def test_fr14154_intake_lesson_pr_targets_monitor_not_harvest(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[MONITOR_SKILL] = "# bobiverse-jeeves-monitor\n\nIntro.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: monitor_tip_sync GHA checkout",
            "body": (
                f"Session summary:\n{SUMMARY_14152}\n\n"
                f"Lessons:\n- {LESSON_14153}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_fr14154")
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-jeeves-monitor):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert MONITOR_SKILL in paths
    assert HARVEST_SKILL not in paths


def test_fr14154_invoke_harvest_dryrun_infers_monitor_book():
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
            SUMMARY_14152,
            "-Lesson",
            LESSON_14153,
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
    assert "skill_book=bobiverse-jeeves-monitor" in proc.stdout
    assert "bobiverse-jeeves-monitor" in proc.stdout