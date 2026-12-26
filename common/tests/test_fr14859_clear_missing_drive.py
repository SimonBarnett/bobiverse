"""FR #14859: Clear-BobiverseJobWorktrees must not abort on missing drive letters.

When git lists a job worktree on a drive this host does not have (e.g. D: on
redqueen while RepoRoot is J:), Join-Path must not throw DriveNotFoundException.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

SCRIPT = ROOT / "common" / "scripts" / "Clear-BobiverseJobWorktrees.ps1"

WIN = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"),
    reason="needs Windows PowerShell",
)


def _load_functions_ps(script: Path, body: str) -> str:
    return (
        "$ErrorActionPreference='Stop'; "
        f"$raw = Get-Content -LiteralPath '{script}' -Raw; "
        "$fn = ($raw -split '(?m)^if \\(-not \\$RepoRoot\\)')[0]; "
        "Invoke-Expression $fn; "
        + body
    )


def test_fr14859_script_pins_missing_drive_continue():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "FR #14859" in text
    assert "function Test-WorktreeDriveAvailable" in text
    assert "worktree drive missing" in text
    prot = text[text.find("function Test-WorktreeProtected") : text.find("function Remove-BobiverseDeepWorktreeDirs")]
    assert "Test-WorktreeDriveAvailable" in prot


@WIN
def test_fr14859_missing_drive_test_worktree_protected_does_not_throw():
    body = (
        "$missing = @('Q','Y','Z') | Where-Object { "
        "-not (Get-PSDrive -Name $_ -ErrorAction SilentlyContinue) } | Select-Object -First 1; "
        "if (-not $missing) { Write-Output 'SKIP no-missing-letter'; exit 0 }; "
        "$p = ($missing + ':\\ai\\worktrees\\bobiverse\\fr-14859-missing'); "
        "try { Join-Path $p '.bobiverse-seat' | Out-Null; "
        "Write-Output 'SKIP joinpath-did-not-throw'; exit 0 } catch { }; "
        "$prot = [bool](Test-WorktreeProtected -Path $p -FullReclaim:$true); "
        "if ($prot) { Write-Output 'FAIL protected-missing-drive'; exit 1 }; "
        "Write-Output 'ok'"
    )
    r = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            _load_functions_ps(SCRIPT, body),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    out = r.stdout or ""
    assert "ok" in out or "SKIP" in out