"""FR #11631: airc-service-net SCM ImagePath must carry IRC args and console log."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

INSTALL = ROOT / "airc" / "scripts" / "Install-AircConsole.ps1"
INSTALL_MSI = ROOT / "airc" / "scripts" / "Install-Airc.ps1"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def test_fr11631_service_net_native_args_include_home_log_machine():
    t = _t(INSTALL)
    assert "FR #11631" in t
    assert "$nativeIrcTail" in t
    tail_start = t.index("# FR #11631 / #3834:")
    tail_window = t[tail_start : tail_start + 1200]
    assert "--home" in tail_window
    assert "--password-file" in tail_window
    reg_line = '$nativeArgs = "$scmNativeArguments $nativeIrcTail --log-file'
    assert reg_line in t


def test_fr11631_install_json_fallback_when_imagepath_bare_service():
    t = _t(INSTALL)
    assert "FR #11631" in t
    assert "priorAppParams" in t and "airc-install.json" in t
    # bare --service ImagePath must still load ConsoleHome from json
    idx = t.index("FR #11631")
    window = t[idx : idx + 900]
    assert "ConsoleHome" in window


def test_fr11631_install_airc_json_fallback_when_no_home_in_imagepath():
    t = _t(INSTALL_MSI)
    assert "FR #11631" in t
    idx = t.index("FR #11631")
    window = t[idx : idx + 800]
    assert "airc-install.json" in window
    assert "ConsoleHome" in window


def test_fr11631_service_options_default_fleet_log_when_service_switch():
    opts = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceOptions.cs"
    t = _t(opts)
    assert "FR #11631" in t or "ResolveDefaultFleetConsoleLog" in t
    assert "ResolveDefaultFleetConsoleLog" in t
    tests = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNet.Tests" / "AircServiceOptionsResolveTests.cs"
    assert tests.is_file()
    assert "Fr11631_ServiceModeWithoutLogFileDefaultsFleetConsoleLog" in _t(tests)