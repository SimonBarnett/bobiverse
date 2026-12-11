"""FR #1110 (SimonBarnett/priority-mcp): no-findings harvest receipts must not open lesson PRs.

Class of MRB #1109 CLOSED not-useful: Ensure-BobiverseHarvestSkillPr with only a
\"No findings. Customer work stayed in the customer repo.\" lesson.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from repo_layout import ROOT

HARVEST = ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"
if not HARVEST.is_file():
    HARVEST = ROOT / "scripts" / "Invoke-BobiverseHarvest.ps1"

import intake

NO_FINDINGS = (
    "No findings. Customer work stayed in the customer repo. "
    "Nothing to add to the generic catalog."
)


def _run_harvest(*extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HARVEST),
            *extra,
            "-IntakeUrl",
            "http://127.0.0.1:9/bob/v1/intake",
        ],
        capture_output=True,
        text=True,
        timeout=90,
        cwd=str(ROOT),
    )


def test_fr1110_script_documents_no_findings_noop():
    text = HARVEST.read_text(encoding="utf-8-sig")
    assert "FR #1110" in text
    assert "Test-HarvestLessonLineIsNoop" in text
    # Stale-base tip class: FR #1110 must not drop parallel harvest gates on main.
    assert "function Test-HarvestFrTwinJobFrLoop" in text
    assert "function Test-HarvestLessonPrBookMatches" in text


def test_fr1110_intake_no_findings_is_noop():
    assert intake.is_noop_harvest_lesson(NO_FINDINGS)
    assert intake.extract_harvest_lessons(
        f"Session summary:\nx\n\nLessons:\n- {NO_FINDINGS}\n"
    ) == []


def test_fr1110_ensure_skill_pr_noop_lessons(tmp_path: Path):
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo="SimonBarnett/priority-mcp",
        book="harvest-priority-skills",
        skill_path=".grok/skills/harvest-agent-skills/SKILL.md",
        lessons=[NO_FINDINGS],
        summary="No findings session closeout",
        filer=intake.FakeGitHubFiler(),
    )
    assert rec.get("state") == "noop"
    assert rec.get("lesson_count") == 0
    assert not rec.get("url")


def test_fr1110_skip_no_findings_lesson(tmp_path: Path):
    r = _run_harvest(
        "-Repo",
        "SimonBarnett/priority-mcp",
        "-Book",
        "harvest-priority-skills",
        "-Summary",
        "No findings. Session did not change the WCF client or a generic Priority skill.",
        "-Lesson",
        NO_FINDINGS,
        "-OutboxDir",
        str(tmp_path / "harvest-outbox"),
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SKIPPED harvest noop/empty lesson" in r.stdout
    assert "Ensure-BobiverseHarvestSkillPr url=" not in r.stdout
    assert "HARVESTED" not in r.stdout
