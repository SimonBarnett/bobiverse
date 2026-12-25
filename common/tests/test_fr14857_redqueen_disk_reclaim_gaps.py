"""FR #14857 digest: SeatDisk _MEI reclaim and Clear missing-drive tolerance."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from repo_layout import ROOT


def _local_machine_id() -> str:
    raw = os.environ.get("BOB_MACHINE_ID") or os.environ.get("COMPUTERNAME") or "localhost"
    return re.sub(r"[^A-Za-z0-9]+", "", raw).lower()

CLEAR = ROOT / "common" / "scripts" / "Clear-BobiverseJobWorktrees.ps1"
SEAT = ROOT / "common" / "scripts" / "Clear-BobiverseSeatDisk.ps1"
REMED = ROOT / "common" / "scripts" / "Invoke-BobiverseDiskStarvationRemediate.ps1"


def test_fr14857_clear_skips_missing_drive_pin():
    text = CLEAR.read_text(encoding="utf-8")
    assert "FR #14859" in text
    assert "function Test-BobiverseWorktreeDriveAvailable" in text
    assert "function Test-BobiverseLiteralPathExists" in text
    assert "skipped-missing-drive" in text


def test_fr14857_seatdisk_reclaims_stale_mei_pin():
    text = SEAT.read_text(encoding="utf-8")
    assert "FR #14861" in text
    assert "function Remove-AgedMeiExtractDirs" in text
    assert "function Test-MeiPathCitedByLiveProcess" in text
    assert "function Get-Win32ProcessCommandLines" in text
    mei = text.split("function Remove-AgedMeiExtractDirs", 1)[1].split("function ", 2)[0]
    assert mei.count("Get-CimInstance Win32_Process") == 0


def test_fr14860_remediator_dryrun_strictmode_json():
    """DryRun must print JSON with ok=true (no StrictMode hashtable literal throw)."""
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(REMED),
            "-Machine",
            _local_machine_id(),
            "-LocalOnly",
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    line = proc.stdout.strip().splitlines()[-1]
    data = json.loads(line)
    assert data.get("ok") is True
    assert data.get("dry_run") is True