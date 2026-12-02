"""FR #11626: strict mode must not throw reading an unset fleet globals stamp."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"

WIN = sys.platform == "win32"
needs_win_ps = pytest.mark.skipif(not WIN, reason="needs Windows PowerShell")


def test_fr11626_strict_mode_reads_stamp_via_get_variable():
    t = COMMON.read_text(encoding="utf-8-sig")
    start = t.index("function Test-BobiverseAircFleetServiceControlGlobalsComplete")
    end = t.index("function Import-BobiverseAircFleetControlPublishGlobal", start)
    block = t[start:end]
    assert "Get-Variable -Name BobiverseAircFleetServiceControlGlobalsPublished" in block
    assert "$global:BobiverseAircFleetServiceControlGlobalsPublished" not in block.split("FR #11626")[1]


@needs_win_ps
def test_fr11626_strict_mode_incomplete_before_import(tmp_path):
    ps = f"""
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
. '{COMMON}'
if (Test-BobiverseAircFleetServiceControlGlobalsComplete) {{ throw 'expected false before Import' }}
Write-Output 'STRICT_OK'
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
    assert "STRICT_OK" in out