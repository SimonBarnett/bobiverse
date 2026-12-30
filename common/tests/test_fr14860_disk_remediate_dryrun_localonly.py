"""FR #14860: -LocalOnly -DryRun must emit ok JSON under Set-StrictMode."""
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


def test_script_pins_json_safe_action_helper():
    text = REMEDIATE.read_text(encoding="utf-8-sig")
    assert "ConvertTo-RemediationActionPsObjects" in text
    assert "function New-RemediationResult" in text
    assert "ConvertTo-RemediationResultJson" in text


def test_localonly_dry_run_emits_actions_array():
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
            "-LocalOnly",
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
    assert isinstance(payload.get("actions"), list)
    assert payload["actions"][0].get("step") == "dry_run"