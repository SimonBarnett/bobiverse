"""FR #11964: Invoke-BobiverseDiskStarvationRemediate StrictMode dry path exits 0."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REMEDIATE = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "Invoke-BobiverseDiskStarvationRemediate.ps1"
)


def _local_machine_id() -> str:
    raw = os.environ.get("BOB_MACHINE_ID") or os.environ.get("COMPUTERNAME", "")
    return "".join(ch for ch in raw if ch.isalnum()).lower()


def test_script_pins_strictmode_helpers():
    text = REMEDIATE.read_text(encoding="utf-8-sig")
    assert "Get-RemediationActionArray" in text
    assert "ConvertTo-RemediationResultHashtable" in text
    assert "@($actions)" not in text


def test_dry_run_exits_zero_with_ok_json():
    mach = _local_machine_id()
    assert mach
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(REMEDIATE),
            "-Machine",
            mach,
            "-DryRun",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    line = (proc.stdout or "").strip().splitlines()[-1]
    payload = json.loads(line)
    assert payload.get("ok") is True
    assert payload.get("dry_run") is True