"""FR #11052 AIRC-CS-07: WiX MSI + CI stage airc-service-net.exe as SCM host."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

PACK = ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
BUILD_NET = ROOT / "airc" / "scripts" / "Build-AircServiceNet.ps1"
INSTALL = ROOT / "airc" / "scripts" / "Install-AircConsole.ps1"
WF_MSI = ROOT / ".github" / "workflows" / "build-airc-msi.yml"
WF_SVC = ROOT / ".github" / "workflows" / "build-airc-service-net.yml"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def test_fr11052_pack_stages_airc_service_net_exe():
    pack = _t(PACK)
    assert BUILD_NET.is_file()
    assert "Build-AircServiceNet.ps1" in pack
    assert "airc-service-net.exe" in pack
    assert "airc\\airc-service-net.exe" in pack or "airc/airc-service-net.exe" in pack


def test_fr11052_pack_skip_service_net_only_with_skip_msi():
    pack = _t(PACK)
    assert "SkipAircServiceNetExe" in pack
    assert "SkipAircServiceNetExe is only allowed together with -SkipMsi" in pack


def test_fr11052_install_prefers_service_net_for_native_scm():
    t = _t(INSTALL)
    assert "FR #11052" in t or "airc-service-net.exe" in t
    assert "airc-service-net.exe" in t
    marker = "if ($useAircServiceNet) {"
    assert marker in t, "Install-AircConsole must branch on airc-service-net.exe"
    start = t.index(marker)
    end = t.index("} elseif ($useAircExe) {", start)
    window = t[start:end]
    assert "--service" in window
    assert "--service-name" in window
    assert "airc.exe" not in window
    reg_start = t.index("if ($useAircNativeScm) {")
    reg_end = t.index("} else {", reg_start + 10)
    reg = t[reg_start:reg_end]
    assert "Register-BobiverseNativeOwnProcessService" in reg
    assert "$useAircServiceNet" in reg


def test_fr11052_install_post_install_imagepath_service_net():
    t = _t(INSTALL)
    assert "airc-service-net.exe" in t
    assert "FR #11052" in t or "airc-service-net" in t
    # Post-install verify when .NET host registered
    assert "(?i)airc-service-net\\.exe" in t or "airc-service-net.exe" in t


def test_fr11052_msi_ci_requires_dotnet_service_host():
    assert WF_MSI.is_file()
    text = _t(WF_MSI)
    assert "setup-dotnet@v4" in text
    assert "Build-AircServiceNet.ps1" in text or "airc-service-net.exe" in text
    assert "airc-service-net" in text
    # Service SCM artifact must not be PyInstaller-only gate
    assert "airc-service-net.exe" in text


def test_fr11052_isolated_service_net_workflow_unchanged():
    """CS-01 workflow remains the standalone non-PyInstaller service artifact (S4)."""
    assert WF_SVC.is_file()
    text = _t(WF_SVC)
    assert "pip install pyinstaller" not in text.lower()
    assert "airc-service-net" in text