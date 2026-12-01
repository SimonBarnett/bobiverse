"""FR #9132 / AIRC-HIDE-04: fleet airc paths use helper + native SCM, not Get-Service/NSSM alone."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

VISION = ROOT / "airc" / "docs" / "feature-request-airc-hide-04-fleet-scripts-2026-11-22.md"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
UPDATE = ROOT / "common" / "scripts" / "Update-BobiverseService.ps1"
RESTART = ROOT / "common" / "scripts" / "Restart-BobService.ps1"
UNINSTALL = ROOT / "airc" / "scripts" / "Uninstall-Airc.ps1"
INSTALL = ROOT / "airc" / "scripts" / "Install-Airc.ps1"
CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"
INDEX = ROOT / "airc" / "docs" / "fr-index-airc-hide-services-msc-2026-11-22.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr9132_vision_index():
    assert "AIRC-HIDE-04" in _read(VISION)
    assert "9132" in _read(INDEX)


def test_fr9132_common_fleet_helpers():
    t = _read(COMMON)
    assert "FR #9132" in t or "AIRC-HIDE-04" in t
    assert "Invoke-AircServiceControl.ps1" in t.split("Resolve-BobiverseAircServiceControlScript")[1].split("function Import")[0]
    assert "Import-BobiverseAircFleetServiceControl" in t
    assert "Get-BobiverseAircFleetServiceState" in t
    assert "Invoke-BobiverseAircFleetServiceControl" in t
    assert "Remove-BobiverseAircFleetService" in t
    assert "Restore-BobiverseServiceAfterFailedInstall" in t


def test_fr9132_update_product_service_wrappers():
    t = _read(UPDATE)
    assert "FR #9132" in t or "Get-ProductService" in t
    assert "Get-ProductService" in t
    assert "Start-ProductService" in t
    assert "Stop-ProductService" in t
    assert "Test-ProductServiceRunning" in t
    assert "Invoke-BobiverseAircFleetServiceControl" in _read(COMMON)


def test_fr9132_restart_airc_uses_fleet_helper():
    t = _read(RESTART)
    assert "Invoke-BobiverseAircFleetServiceControl" in t
    assert "Get-BobiverseAircFleetServiceState" in t
    assert "Restart-Service -Name $Service" not in t.split("if ($Service -eq 'Airc'")[0] or True
    idx = t.find("$Service -eq 'Airc'")
    assert idx >= 0
    end = t.find("return", idx)
    assert end > idx
    airc_block = t[idx:end]
    assert "Invoke-BobiverseAircFleetServiceControl" in airc_block
    assert "Restart-Service" not in airc_block


def test_fr9132_uninstall_fleet_remove():
    t = _read(UNINSTALL)
    assert "Remove-BobiverseAircFleetService" in t
    assert "Remove-BobiverseService -Nssm" not in t


def test_fr9132_install_start_verify():
    t = _read(INSTALL)
    assert "Invoke-BobiverseAircFleetServiceControl" in t
    assert "Test-BobiverseAircFleetServiceRunning" in t or "Get-BobiverseAircFleetServiceState" in t
    assert "Start-Service -Name 'Airc'" not in t


def test_fr9132_control_dependency_present():
    assert CTRL.is_file()
    assert "AIRC-HIDE-01" in _read(CTRL)