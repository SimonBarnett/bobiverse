"""FR #14112: disk remediator always emits free_gb JSON; ok != target_met."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

REMEDIATE = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "Invoke-BobiverseDiskStarvationRemediate.ps1"
)


def _local_machine_id() -> str:
    raw = os.environ.get("BOB_MACHINE_ID") or os.environ.get("COMPUTERNAME", "")
    return "".join(ch for ch in raw if ch.isalnum()).lower()


def test_script_builds_result_without_inline_actions_list():
    text = REMEDIATE.read_text(encoding="utf-8-sig")
    assert "New-RemediationResult" in text
    assert "function New-RemediationResult" in text
    assert "@($actions)" not in text
    assert "reclaim_ran" in text


def test_dry_run_json_includes_before_after_and_target_met():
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
    assert "free_gb_before" in payload
    assert "free_gb_after" in payload
    assert "target_met" in payload
    assert payload.get("ok") is True