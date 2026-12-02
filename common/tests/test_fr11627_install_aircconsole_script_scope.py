"""FR #11627: ai-root helpers work when Install-AircConsole skips dot-sourcing Common."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"

WIN = sys.platform == "win32"
needs_win_ps = pytest.mark.skipif(not WIN, reason="needs Windows PowerShell")


def test_fr11627_initialize_defaults_helper_present():
    t = COMMON.read_text(encoding="utf-8-sig")
    assert "function Initialize-BobiverseAiRootScriptDefaults" in t
    assert "Initialize-BobiverseAiRootScriptDefaults" in t.split("function Get-BobiverseServiceAiDirs")[0]
    sel_start = t.index("function Select-BobiverseAiRoot")
    sel_end = t.index("function Get-BobiverseFixedDisks", sel_start)
    assert "Initialize-BobiverseAiRootScriptDefaults" in t[sel_start:sel_end]


@needs_win_ps
def test_fr11627_child_scope_without_script_variables(tmp_path):
    """Helpers visible but $script: lists unset (Install-AircConsole skip-dot-source class)."""
    ps = f"""
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
. '{COMMON}'
Remove-Variable -Name BobiverseAiServices -Scope Script -Force
Remove-Variable -Name BobiverseAiProducts -Scope Script -Force
$dirs = @(Get-BobiverseServiceAiDirs)
$sel = Select-BobiverseAiRoot -Disks @() -ServiceDirs @() -SystemDrive 'C:' -Override 'Z:\\ai'
Write-Output ("DIRS=" + $dirs.Count)
Write-Output ("PATH=" + $sel.Path)
Write-Output 'SCOPE_OK'
"""
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(tmp_path),
    )
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0, out
    assert "SCOPE_OK" in out
    assert "PATH=Z:\\ai" in out.replace("Z:/ai", "Z:\\ai")