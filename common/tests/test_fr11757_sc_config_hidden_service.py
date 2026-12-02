"""FR #11757: hidden Airc SCM must reconfig via SYSTEM or registry when sc config returns 5."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCM = ROOT / "common" / "scripts" / "Invoke-BobiverseServiceScm.ps1"
NATIVE = ROOT / "common" / "scripts" / "Register-BobiverseNativeOwnProcessService.ps1"
INSTALL = ROOT / "airc" / "scripts" / "Install-AircConsole.ps1"


def _register_native_body() -> str:
    text = NATIVE.read_text(encoding="utf-8-sig")
    start = text.index("function Register-BobiverseNativeOwnProcessService")
    return text[start : text.index("function Register-BobiverseNativeOwnProcessServiceSelfTest", start)]


def test_scm_helper_exposes_config_orchestrator():
    t = SCM.read_text(encoding="utf-8-sig")
    assert "function Invoke-BobiverseServiceScConfig" in t
    assert "FR #11757" in t
    assert "Set-BobiverseNativeServiceConfigRegistry" in t
    assert "Invoke-BobiverseScExeViaSystem" in t


def test_config_tries_direct_then_system_then_registry():
    t = SCM.read_text(encoding="utf-8-sig")
    block = t[t.index("function Invoke-BobiverseServiceScConfig") : t.index("function Invoke-BobiverseServiceScSelfTest")]
    assert "Test-BobiverseScAccessDenied" in block
    assert "Invoke-BobiverseScExeViaSystem" in block
    assert "Set-BobiverseNativeServiceConfigRegistry" in block
    assert "Test-Path -LiteralPath $key" in block
    direct = block.index("sc.exe @configArgs") if "sc.exe @configArgs" in block else block.index("& $sc @configArgs")
    system = block.index("Invoke-BobiverseScExeViaSystem")
    registry = block.index("Set-BobiverseNativeServiceConfigRegistry")
    assert direct < system < registry


def test_native_register_uses_config_helper_not_raw_throw():
    reg = _register_native_body()
    assert "Invoke-BobiverseServiceScConfig" in reg
    assert 'throw "sc config $Name failed' not in reg


def test_native_script_loads_scm_helper_when_needed():
    t = NATIVE.read_text(encoding="utf-8-sig")
    assert "Invoke-BobiverseServiceScm.ps1" in t
    assert "Import-BobiverseNativeServiceScmIfNeeded" in t


def test_install_console_still_keeps_service_on_upgrade():
    t = INSTALL.read_text(encoding="utf-8-sig")
    assert "Remove-BobiverseServiceScOnly -Name $Name -KeepService" in t


def test_existed_upgrade_imports_scm_helper_before_sc_config():
    reg = _register_native_body()
    existed = reg[reg.index("if ($existed)") : reg.index("} else {", reg.index("if ($existed)"))]
    assert existed.index("Import-BobiverseNativeServiceScmIfNeeded") < existed.index(
        "Invoke-BobiverseServiceScConfig"
    )


def test_sc_config_system_path_passes_full_config_argv():
    t = SCM.read_text(encoding="utf-8-sig")
    block = t[
        t.index("function Invoke-BobiverseServiceScConfig") : t.index(
            "function Invoke-BobiverseServiceScSelfTest"
        )
    ]
    assert "Invoke-BobiverseScExeViaSystem -ScArgs $configArgs" in block


def test_registry_fallback_maps_start_auto_to_dword_2():
    t = SCM.read_text(encoding="utf-8-sig")
    reg_fn = t[
        t.index("function Set-BobiverseNativeServiceConfigRegistry") : t.index(
            "function Invoke-BobiverseServiceScConfig"
        )
    ]
    assert "default { 2 }" in reg_fn
    assert "Start -Value $startDword -Type DWord" in reg_fn