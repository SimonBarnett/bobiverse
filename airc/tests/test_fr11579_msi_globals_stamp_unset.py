"""FR #11579: unset global stamp must not throw under Stop when MSI dot-sources Import."""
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


def test_fr11579_globals_complete_reads_stamp_without_throw():
    """Stamp probe must use Get-Variable (or equivalent), not bare $global: read (issue #11579)."""
    t = COMMON.read_text(encoding="utf-8-sig")
    start = t.index("function Test-BobiverseAircFleetServiceControlGlobalsComplete")
    end = t.index("function Import-BobiverseAircFleetControlPublishGlobal", start)
    block = t[start:end]
    assert "BobiverseAircFleetServiceControlGlobalsPublished" in block
    assert not re.search(
        r"\$stamp\s*=\s*\$global:BobiverseAircFleetServiceControlGlobalsPublished\b",
        block,
    ), "bare $global: read throws when unset under ErrorAction Stop (msiexec 1603)"


@needs_win_ps
def test_fr11579_import_before_stamp_initialized(tmp_path):
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
if (-not (Test-BobiverseAircFleetServiceControlGlobalsComplete)) {{
  Import-BobiverseAircFleetServiceControl
}}
if (-not (Test-BobiverseAircFleetServiceControlGlobalsComplete)) {{ throw 'not complete after import' }}
Write-Output 'STAMP_UNSET_OK'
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
    assert "STAMP_UNSET_OK" in out