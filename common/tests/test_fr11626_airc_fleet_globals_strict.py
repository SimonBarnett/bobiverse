"""FR #11626: Test-BobiverseAircFleetServiceControlGlobalsComplete must not read unset globals under Set-StrictMode."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"

WIN = sys.platform == "win32"
needs_win_ps = pytest.mark.skipif(not WIN, reason="needs Windows PowerShell")


def _read() -> str:
    return COMMON.read_text(encoding="utf-8-sig")


def test_fr11626_complete_uses_get_variable_for_published_stamp():
    t = _read()
    start = t.index("function Test-BobiverseAircFleetServiceControlGlobalsComplete")
    end = t.index("function Import-BobiverseAircFleetControlPublishGlobal", start)
    block = t[start:end]
    assert "Get-Variable -Name BobiverseAircFleetServiceControlGlobalsPublished -Scope Global" in block
    assert not re.search(
        r"\$stamp\s*=\s*\$global:BobiverseAircFleetServiceControlGlobalsPublished",
        block,
    ), "direct global read throws when the stamp was never set (Set-StrictMode install path)"


@needs_win_ps
def test_fr11626_complete_false_under_strict_when_stamp_unset(tmp_path):
    """Fresh session + StrictMode: missing stamp must mean not published, not throw."""
    ps = f"""
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
. '{COMMON}'
Remove-Variable -Name BobiverseAircFleetServiceControlGlobalsPublished -Scope Global -ErrorAction SilentlyContinue
if (Test-BobiverseAircFleetServiceControlGlobalsComplete) {{ throw 'unset stamp must be incomplete' }}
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