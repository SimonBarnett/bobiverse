"""FR #11051 / AIRC-CS-06: CLI status targets .NET SCM name; post-hide RUNNING guard."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"
INSTALL = ROOT / "airc" / "scripts" / "Install-Airc.ps1"
HIDE = ROOT / "common" / "scripts" / "Set-BobiverseAircServicesMscHide.ps1"
CLI = ROOT / "airc" / "dotnet" / "AircServiceNet" / "ServiceCli.cs"
DOC = ROOT / "airc" / "docs" / "feature-request-airc-cs-06-status-helper-dotnet.md"

WIN = sys.platform == "win32"
needs_win_ps = pytest.mark.skipif(not WIN, reason="needs Windows PowerShell")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr11051_doc_exists():
    assert DOC.is_file()
    t = _read(DOC)
    assert "11051" in t or "AIRC-CS-06" in t
    assert "AircNet" in t


def test_fr11051_dotnet_name_matches_service_cli():
    cli = _read(CLI)
    m = re.search(r'DefaultServiceName\s*=\s*"([^"]+)"', cli)
    assert m, "ServiceCli.DefaultServiceName"
    ctrl = _read(CTRL)
    m2 = re.search(r"\$AircDotNetStatusServiceName\s*=\s*'([^']+)'", ctrl)
    assert m2
    assert m2.group(1) == m.group(1) == "AircNet"


def test_fr11051_status_helper_pins():
    t = _read(CTRL)
    assert "FR #11051" in t or "11051" in t
    assert "$ServiceName = 'Airc'" in t
    assert "$AircDotNetStatusServiceName = 'AircNet'" in t
    assert "function Get-AircServiceState" in t
    status_block = t[t.index("    'status' {") : t.index("    'start' {")]
    assert "-Name $AircDotNetStatusServiceName" in status_block or "-Name $qName" in status_block
    assert "UNKNOWN" in status_block and "ExitCode" in status_block
    assert "ACCESS_DENIED" in status_block
    assert "$QueryName" in t


def test_fr11051_install_post_hide_requires_running():
    t = _read(INSTALL)
    assert "FR #11051" in t or "11024" in t
    idx = t.index("Set-BobiverseAircServicesMscHide", t.index("INFO FR #3394 starting Airc"))
    block = t[idx : idx + 900]
    assert "RUNNING via=" in block
    assert "-QueryName 'Airc'" in block


def test_fr11051_hide_guard_rejects_system_lc_deny():
    t = _read(HIDE)
    assert "Test-BobiverseAircHideSddlAllowsSystemStatusQuery" in t
    assert "FR #11051" in t
    assert "Set-BobiverseAircServicesMscHide" in t


@needs_win_ps
def test_fr11051_selftest_airc_control():
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(CTRL),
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
def test_fr11051_dry_run_status_targets_aircnet():
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(CTRL),
            "-Action",
            "status",
            "-DryRun",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "dry-run status AircNet" in r.stdout