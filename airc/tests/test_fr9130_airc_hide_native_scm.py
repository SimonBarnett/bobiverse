"""FR #9130 / AIRC-HIDE-02: native SCM host for Airc — no NSSM at runtime."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

INSTALL = ROOT / "airc" / "scripts" / "Install-AircConsole.ps1"
NATIVE_REG = ROOT / "common" / "scripts" / "Register-BobiverseNativeOwnProcessService.ps1"
SCM_HOST = ROOT / "airc" / "scripts" / "airc_scm_host.py"
SERVICE = ROOT / "airc" / "scripts" / "airc_console_service.py"
VISION = ROOT / "airc" / "docs" / "feature-request-airc-hide-02-native-scm-2026-11-22.md"
BUILD = ROOT / "airc" / "scripts" / "Build-Airc.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"

WIN = sys.platform == "win32"
needs_win_ps = pytest.mark.skipif(not WIN, reason="needs Windows PowerShell")


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr9130_vision_links_issue():
    assert "9130" in _read(VISION) or "AIRC-HIDE-02" in _read(VISION)
    assert "nssm" in _read(VISION).lower()
    assert "airc.exe" in _read(VISION)


def test_fr9130_native_register_script_pins():
    t = _read(NATIVE_REG)
    assert "FR #9130" in t or "AIRC-HIDE-02" in t
    assert "Register-BobiverseNativeOwnProcessService" in t
    assert "sc.exe create" in t or "sc.exe @createArgs" in t
    assert "sc.exe failure" in t
    assert "nssm.exe" in t.lower()
    assert "Remove-BobiverseServiceScOnly" in t


def test_fr9130_install_airc_exe_uses_native_not_nssm_install():
    t = _read(INSTALL)
    marker = "if ($useAircNativeScm) {\n    if (-not (Get-Command Register-BobiverseNativeOwnProcessService"
    assert marker in t, "native SCM registration block missing from Install-AircConsole.ps1"
    assert "Register-BobiverseNativeOwnProcessService -Name" in t
    start = t.index(marker)
    reg = t.index("Register-BobiverseNativeOwnProcessService -Name", start)
    window = t[start:reg + 200]
    assert "nssm install" not in window
    assert "--log-file" in window or "$useAircServiceNet" in window
    assert "FR #9130" in window or "native SCM" in window or "FR #11052" in window
    pyi = t.index("} elseif ($useAircExe) {")
    pyi_end = t.index("} else {", pyi)
    pyi_win = t[pyi:pyi_end]
    assert "nssm install" not in pyi_win


def test_fr9130_airc_exe_scm_host_module():
    t = _read(SCM_HOST)
    assert "StartServiceCtrlDispatcher" in t
    assert "RegisterServiceCtrlHandler" in t
    assert "try_run_as_windows_service" in t


def test_fr9130_service_main_wires_scm_host():
    t = _read(SERVICE)
    assert "airc_scm_host" in t
    assert "try_run_as_windows_service" in t
    assert "scm-stop" in t
    scm_idx = t.index("try_run_as_windows_service(_run_console)")
    # FR #9130 MRB pin: SCM path must run before interactive AircConsoleService.run fallback.
    fallback = t.index("return AircConsoleService(args).run()", scm_idx)
    assert fallback > scm_idx


def test_fr9130_bobiverse_common_no_utf8_bom():
    raw = COMMON.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "Bobiverse-Common.ps1 must be UTF-8 without BOM"


def test_fr9130_build_hidden_import_scm_host():
    text = _read(BUILD)
    assert "airc_scm_host" in text
    # FR #11021: native SCM requires onedir (onefile re-exec breaks OWN_PROCESS).
    assert "--onedir" in text
    assert "--onefile" not in text


def test_fr9130_common_reads_native_imagepath():
    t = _read(COMMON)
    assert "FR #9130" in t
    assert "ImagePath" in t


@needs_win_ps
def test_fr9130_native_register_selftest():
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(NATIVE_REG),
            "-SelfTest",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SELFTEST OK" in r.stdout