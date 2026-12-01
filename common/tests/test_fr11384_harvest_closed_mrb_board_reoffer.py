"""FR #11384: harvest must skip Re-offered FR on closed MRB board lesson variants (FR #4371 class)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from repo_layout import ROOT

HARVEST = ROOT / "scripts" / "Invoke-BobiverseHarvest.ps1"
if not HARVEST.is_file():
    HARVEST = ROOT / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"

_SKIP = (
    "SKIPPED harvest CLOSED-duplicate lesson loop",
    "SKIPPED harvest lesson-review loop (FR #4780/#4917)",
    "SKIPPED harvest lesson/pin job (FR #4917)",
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
        timeout=60,
        cwd=str(ROOT),
    )


def test_harvest_script_documents_fr11384_closed_mrb_board_skip():
    text = HARVEST.read_text(encoding="utf-8-sig")
    assert "FR #11384" in text
    assert "Re-offered FR on closed MRB board" in text or "Re-offered\\s+FR\\s+on\\s+closed\\s+MRB\\s+board" in text


def test_harvest_skips_reoffered_fr_on_closed_mrb_board_product_repo(tmp_path: Path):
    """hours-mcp#46 class: lesson title uses closed MRB board wording, not already-merged MRB."""
    r = _run_harvest(
        "-Repo",
        "SimonBarnett/hours-mcp",
        "-Summary",
        "MRB hours-mcp#46 harvest-lesson CLOSED duplicate: Re-offered FR on closed MRB board",
        "-Lesson",
        "Re-offered FR on closed MRB board: job-mrb CAST IRON already covers the re-offer playbook; CLOSE harvest tip; never Closes a product FR.",
        "-OutboxDir",
        str(tmp_path / "harvest-outbox"),
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert any(m in r.stdout for m in _SKIP), r.stdout
    assert "HARVESTED" not in r.stdout
    assert "QUEUED" not in r.stdout
    out = tmp_path / "harvest-outbox"
    assert not list(out.glob("*.json")) if out.exists() else True