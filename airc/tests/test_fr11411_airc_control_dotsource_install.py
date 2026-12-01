"""FR #11411: Invoke-AircServiceControl must be safe to dot-source for Install-Airc fleet helpers."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"

WIN = sys.platform == "win32"
needs_win_ps = pytest.mark.skipif(not WIN, reason="needs Windows PowerShell")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig")


def test_fr11411_resolve_prefers_repo_airc_before_ai_root():
    t = _read(COMMON)
    start = t.index("function Resolve-BobiverseAircServiceControlScript")
    end = t.index("function Resolve-BobiverseServiceScmScript", start)
    block = t[start:end]
    repo = "Join-Path $repoRoot 'airc\\scripts\\Invoke-AircServiceControl.ps1'"
    ai = "Join-Path $ai 'airc\\scripts\\Invoke-AircServiceControl.ps1'"
    assert repo in block
    assert ai in block
    assert block.index(repo) < block.index(ai), "worktree/repo airc must resolve before live <ai root> copy"


def test_fr11411_control_dotsource_guard_before_switch():
    t = _read(CTRL)
    assert "FR #11411" in t or "11411" in t
    assert "MyInvocation.InvocationName" in t
    self_idx = t.find("if ($SelfTest)")
    guard_idx = t.find("MyInvocation.InvocationName", self_idx)
    assert guard_idx > self_idx > 0
    switch_idx = t.find("$act = $Action.ToLowerInvariant()")
    assert switch_idx > guard_idx, "guard must precede CLI switch (dot-source must not run status/exit)"
    tail = t[guard_idx : switch_idx + 80]
    assert "-eq '.'" in tail or '-eq "."' in tail
    assert "function Get-AircServiceState" in t
    assert t.index("function Get-AircServiceState") < guard_idx


def test_fr11411_import_verifies_helpers_after_dotsource():
    t = _read(COMMON)
    assert "FR #11411" in t or "11411" in t
    assert "Import-BobiverseAircFleetControlPublishGlobal" in t
    assert "function:global:" in t
    start = t.index("function Import-BobiverseAircFleetServiceControl")
    end = t.index("function Get-BobiverseAircFleetServiceState", start)
    block = t[start:end]
    assert "Get-AircServiceState" in block
    assert "Invoke-AircServiceControlAction" in block
    assert re.search(r"Get-Command\s+Get-AircServiceState", block)
    assert ". $ctrl" in block


@needs_win_ps
def test_fr11411_dotsource_defines_helpers_without_cli_exit(tmp_path):
    """Live: dot-source must define fleet helpers and not run status (no exit 2 during Import)."""
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{CTRL}'
if (-not (Get-Command Get-AircServiceState -CommandType Function -EA Stop)) {{ throw 'missing Get-AircServiceState' }}
if (-not (Get-Command Invoke-AircServiceControlAction -CommandType Function -EA Stop)) {{ throw 'missing Invoke-AircServiceControlAction' }}
Write-Output 'DOTSOURCE_OK'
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
    assert "DOTSOURCE_OK" in out
    assert " via=" not in out, "status CLI must not run on dot-source"


@needs_win_ps
def test_fr11411_import_bobiverse_airc_fleet_path(tmp_path):
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
Import-BobiverseAircFleetServiceControl
$st = Get-BobiverseAircFleetServiceState
Write-Output ("STATE=" + $st)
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
    assert "STATE=" in out