"""FR #11573: UPDATE Apply must bootstrap airc fleet service control before start/stop/heal."""
from __future__ import annotations

from repo_layout import ROOT

UPD = ROOT / "common" / "scripts" / "Update-BobiverseService.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"


def test_fr11573_apply_imports_common_and_airc_fleet_at_entry():
    t = UPD.read_text(encoding="utf-8-sig")
    assert "FR #11573" in t
    assert "function Import-BobiverseUpdateApplyCommon" in t
    apply = t[t.index("function Invoke-Apply") : t.index("# ---------------------------------------------------------------- Check mode")]
    entry = apply[: apply.index("try {", apply.index("$mutex = New-Object"))]
    assert "Import-BobiverseUpdateApplyCommon" in entry


def test_fr11573_detached_apply_copies_flat_airc_control_scripts():
    t = UPD.read_text(encoding="utf-8-sig")
    start = t[t.index("function Start-DetachedApply") : t.index("function Wait-ServiceState")]
    assert "FR #11573" in start
    assert "Invoke-AircServiceControl.ps1" in start
    assert "Invoke-BobiverseServiceScm.ps1" in start
    assert "Bobiverse-Common.ps1" in start


def test_fr11573_fleet_control_reimports_when_action_helper_missing():
    t = COMMON.read_text(encoding="utf-8-sig")
    assert "FR #11573" in t
    start = t.index("function Invoke-BobiverseAircFleetServiceControl")
    end = t.index("function Remove-BobiverseAircFleetService", start)
    block = t[start:end]
    assert "BobiverseAircFleetServiceControlGlobalsPublished = $null" in block
    assert "Invoke-AircServiceControlAction" in block