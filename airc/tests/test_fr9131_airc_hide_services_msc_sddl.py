"""FR #9131 / AIRC-HIDE-03: SO Services.msc hide SDDL on service Airc."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

HIDE = ROOT / "common" / "scripts" / "Set-BobiverseAircServicesMscHide.ps1"
INSTALL = ROOT / "airc" / "scripts" / "Install-Airc.ps1"
VISION = ROOT / "airc" / "docs" / "feature-request-airc-hide-03-sddl-msc-2026-11-22.md"
INDEX = ROOT / "airc" / "docs" / "fr-index-airc-hide-services-msc-2026-11-22.md"

LOCKED_PREFIX = (
    "D:(D;;DCLCWPDTSD;;;IU)(D;;DCLCWPDTSD;;;SU)(D;;DCLCWPDTSD;;;BA)"
)

WIN = sys.platform == "win32"
needs_win_ps = pytest.mark.skipif(not WIN, reason="needs Windows PowerShell")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr9131_vision_index_link_issue():
    assert "#9131" in _read(VISION) or "9131" in _read(INDEX)
    assert "AIRC-HIDE-03" in _read(VISION)
    assert "sdset" in _read(VISION).lower()
    assert LOCKED_PREFIX in _read(VISION)


def test_fr9131_hide_script_pins():
    assert HIDE.is_file(), HIDE
    assert not HIDE.read_bytes().startswith(b"\xef\xbb\xbf")
    t = _read(HIDE)
    assert "FR #9131" in t or "AIRC-HIDE-03" in t
    assert "Get-BobiverseAircServicesMscHideSddl" in t
    assert LOCKED_PREFIX in t
    assert "sdset" in t
    assert "Test-BobiverseAircServicesMscHideApplied" in t
    assert "throw" in t.lower()


def test_fr9131_install_airc_applies_hide_after_start():
    t = _read(INSTALL)
    assert "Set-BobiverseAircServicesMscHide" in t
    assert "FR #9131" in t or "AIRC-HIDE-03" in t
    assert "Set-BobiverseAircServicesMscHide.ps1" in t
    # Hide SDDL must run after fleet start so the installer can start Airc before DACL tightens (FR #9132).
    anchor = "INFO FR #3394 starting Airc after Protect FailClosed"
    start_idx = t.index(anchor)
    start_svc = t.index("Invoke-BobiverseAircFleetServiceControl -Action 'start'", start_idx)
    hide_idx = t.index("Set-BobiverseAircServicesMscHide", start_idx)
    assert hide_idx > start_svc
    block = t[hide_idx : hide_idx + 1200]
    assert "Invoke-AircServiceControl" in block
    assert "hasAircExe" in block


@needs_win_ps
def test_fr9131_hide_sddl_selftest():
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HIDE),
            "-SelfTest",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SELFTEST OK" in r.stdout
    assert "FAIL " not in r.stdout


def test_fr9131_install_dotsources_hide_from_common_when_split():
    t = _read(INSTALL)
    assert "common\\scripts\\Set-BobiverseAircServicesMscHide.ps1" in t
    assert "$splitRepo" in t