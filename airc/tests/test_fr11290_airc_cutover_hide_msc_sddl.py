"""FR #11290: flamingo .NET cutover must apply Services.msc hide SDDL like Install-Airc."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

CUTOVER = ROOT / "airc" / "scripts" / "Invoke-AircServiceNetFlamingoCutover.ps1"
HIDE = ROOT / "common" / "scripts" / "Set-BobiverseAircServicesMscHide.ps1"
LOCKED_PREFIX = "D:(D;;DCLCWPDTSD;;;IU)"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_fr11290_cutover_dotsources_hide_from_common():
    t = _read(CUTOVER)
    assert "Set-BobiverseAircServicesMscHide.ps1" in t
    assert "common\\scripts" in t
    assert "Set-BobiverseAircServicesMscHide" in t
    assert "11290" in t or "9131" in t


def test_fr11290_cutover_applies_hide_after_production_running():
    t = _read(CUTOVER)
    prod_wait = t.rindex("Wait-ServiceNetRunning -Name $ProductionServiceName")
    hide_idx = t.index("Invoke-AircServiceNetCutoverApplyMscHide", prod_wait)
    assert hide_idx > prod_wait
    fn = t[t.index("function Invoke-AircServiceNetCutoverApplyMscHide") :]
    assert "Set-BobiverseAircServicesMscHide" in fn
    assert "Test-BobiverseAircServicesMscHideApplied" in fn


def test_fr11290_cutover_hide_after_helper_status_ok():
    """Hide must not run before Invoke-AircServiceControl reports RUNNING (FR #11051 parity)."""
    t = _read(CUTOVER)
    status_anchor = "Invoke-AircServiceControl did not report RUNNING"
    cutover_hide = t.rindex("Invoke-AircServiceNetCutoverApplyMscHide")
    status_idx = t.rindex("Invoke-AircServiceControl", 0, cutover_hide)
    assert status_idx < cutover_hide
    assert status_anchor in t


def test_fr11290_cutover_already_native_still_applies_hide():
    t = _read(CUTOVER)
    early = t.index("if (-not $needCutover)")
    assert "Invoke-AircServiceNetCutoverApplyMscHide" in t[early : early + 300]