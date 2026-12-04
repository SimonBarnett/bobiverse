"""FR #12196: Invoke-JeevesMonitorCheck must not end the caller process."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from repo_layout import REPO

SCRIPT = REPO / "jeeves" / "scripts" / "Invoke-JeevesMonitorCheck.ps1"


def test_exit_only_when_started_with_file() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "function Complete-JeevesMonitorCheck" in text
    assert "$global:JeevesMonitorCheckExitCode" in text
    assert "exit $Code" in text
    bare = [ln.strip() for ln in text.splitlines() if re.match(r"exit\b", ln.strip())]
    assert bare == []


def test_call_operator_returns_to_caller() -> None:
    if not shutil.which("powershell.exe"):
        return
    probe = r"""
$global:JeevesMonitorCheckExitCode = $null
& $env:FR12196_SCRIPT -Check health -DryRun -SkipSync
Write-Output ("STILL_ALIVE code=" + $global:JeevesMonitorCheckExitCode)
"""
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", probe],
        env={**dict(**__import__("os").environ), "FR12196_SCRIPT": str(SCRIPT)},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert "STILL_ALIVE" in proc.stdout
