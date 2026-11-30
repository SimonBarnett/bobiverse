"""MRB #10915 hostile: Update airc wait/heal paths stay off Get-Service (FR #9132)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

UPDATE = ROOT / "common" / "scripts" / "Update-BobiverseService.ps1"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_mrb10915_wait_service_state_airc_uses_fleet_helper():
    t = _read(UPDATE)
    idx = t.find("function Wait-ServiceState")
    assert idx >= 0
    block = t[idx : t.find("function Get-ExternalHomes", idx)]
    assert "Wait-BobiverseAircFleetServiceState" in block
    assert "Get-Service -Name $Name" in block  # fallback for bob/jeeves only
    airc_idx = block.find("$Product -eq 'airc'")
    gs_idx = block.find("Get-Service -Name $Name")
    assert airc_idx >= 0 and airc_idx < gs_idx


def test_mrb10915_heal_watchdog_airc_script_uses_fleet_helper():
    t = _read(UPDATE)
    idx = t.find("function Start-ApplyTimeoutWatchdog")
    assert idx >= 0
    block = t[idx : t.find("function Start-DetachedApply", idx)]
    assert "Test-BobiverseAircFleetServiceRunning" in block
    assert "Invoke-BobiverseAircFleetServiceControl" in block
    airc_branch = block[block.find("if ($Product -eq 'airc')") : block.find("} else {", block.find("if ($Product -eq 'airc')"))]
    assert "Get-Service" not in airc_branch


def test_mrb10915_restore_after_failed_install_wires_airc_probes():
    common = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
    t = _read(common)
    idx = t.find("function Restore-BobiverseServiceAfterFailedInstall")
    assert idx >= 0
    block = t[idx : idx + 2500]
    assert "FR #9132" in block or "AIRC-HIDE-04" in block
    assert "Get-BobiverseAircFleetServiceObject" in block
    assert "Invoke-BobiverseAircFleetServiceControl" in block