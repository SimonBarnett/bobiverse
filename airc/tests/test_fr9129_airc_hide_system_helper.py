"""FR #9129 / AIRC-HIDE-01: SYSTEM-capable Airc service control helper."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts" / "Invoke-BobiverseServiceScm.ps1"
AIRCP = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"
VISION = ROOT / "airc" / "docs" / "feature-request-airc-hide-01-system-helper-2026-11-22.md"
INDEX = ROOT / "airc" / "docs" / "fr-index-airc-hide-services-msc-2026-11-22.md"

WIN = sys.platform == "win32"
needs_win_ps = pytest.mark.skipif(not WIN, reason="needs Windows PowerShell")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr9129_vision_index_link_issue():
    assert "#9129" in _read(VISION) or "9129" in _read(INDEX)
    idx = _read(INDEX)
    assert "AIRC-HIDE-01" in idx
    assert "Invoke-AircServiceControl" in _read(VISION) or "SYSTEM" in _read(VISION)


def test_fr9129_scripts_exist_no_bom():
    for p in (COMMON, AIRCP):
        assert p.is_file(), p
        assert not p.read_bytes().startswith(b"\xef\xbb\xbf")
        assert "\ufeff" not in _read(p)


def test_fr9129_common_scm_pins():
    t = _read(COMMON)
    assert "FR #9129" in t or "AIRC-HIDE-01" in t
    assert "ConvertFrom-BobiverseScQueryOutput" in t
    assert "Test-BobiverseServiceCmdletDenied" in t
    assert "Invoke-BobiverseServiceScViaSystem" in t
    assert "New-ScheduledTaskPrincipal" in t
    assert "SYSTEM" in t
    assert "sc.exe" in t
    assert "Get-Service" in t  # probe only, not sole control
    assert "Start-Service" not in t
    assert "Stop-Service" not in t


def test_fr9129_airc_control_pins():
    t = _read(AIRCP)
    assert "AIRC-HIDE-01" in t or "9129" in t
    assert "$ServiceName = 'Airc'" in t
    assert "$AircDotNetStatusServiceName = 'AircNet'" in t or "11051" in t
    assert "status" in t and "restart" in t
    assert "Invoke-BobiverseServiceScm.ps1" in t
    assert "Test-BobiverseServiceCmdletDenied" in t
    assert "Get-AircServiceState" in t
    assert "Start-Service -Name" not in t and "Start-Service Airc" not in t
    assert "Stop-Service -Name" not in t and "Stop-Service Airc" not in t
    assert "Restart-Service Airc" not in t and "Restart-Service -Name" not in t
    assert "-notmatch 'Start-Service" in t  # selftest pins no cmdlet control


@needs_win_ps
def test_fr9129_selftest_common_scm():
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(COMMON),
            "-SelfTest",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SELFTEST OK" in r.stdout


@needs_win_ps
def test_fr9129_selftest_airc_control():
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(AIRCP),
            "-SelfTest",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SELFTEST OK" in r.stdout


def test_fr9129_status_falls_back_when_cmdlet_denied():
    """When cmdlet probe is denied, status path must use SCM helper (not Get-Service only)."""
    t = _read(AIRCP)
    block = t[t.index("function Get-AircServiceState") : t.index("function Invoke-AircServiceControlAction")]
    assert "Test-BobiverseServiceCmdletDenied" in block
    assert "Get-BobiverseServiceScState" in block
    assert block.index("Get-BobiverseServiceScState") > block.index("Test-BobiverseServiceCmdletDenied")