"""FR #11427: airc 3.0.0 MSI 1603 — flat InstallRoot\\scripts must resolve helpers and dot-source import."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"


def _block(text: str, func: str, end: str) -> str:
    start = text.index(f"function {func}")
    stop = text.index(end, start)
    return text[start:stop]


def test_fr11427_control_resolver_flat_scripts_first():
    """MSI lays Invoke-AircServiceControl beside Bobiverse-Common under InstallRoot\\scripts."""
    t = COMMON.read_text(encoding="utf-8-sig")
    block = _block(t, "Resolve-BobiverseAircServiceControlScript", "function Resolve-BobiverseServiceScmScript")
    flat = "Join-Path $PSScriptRoot 'Invoke-AircServiceControl.ps1'"
    split = "Join-Path $PSScriptRoot '..\\airc\\scripts\\Invoke-AircServiceControl.ps1'"
    assert flat in block and split in block
    assert block.index(flat) < block.index(split)


def test_fr11427_scm_resolver_flat_install_root_scripts_and_common():
    t = COMMON.read_text(encoding="utf-8-sig")
    block = _block(t, "Resolve-BobiverseServiceScmScript", "function Import-BobiverseAircFleetServiceControl")
    assert "Join-Path $InstallRoot 'scripts\\Invoke-BobiverseServiceScm.ps1'" in block
    assert "Join-Path $installRootGuess 'common\\scripts\\Invoke-BobiverseServiceScm.ps1'" in block


def test_fr11427_control_script_calls_scm_resolver_with_scripts_dir():
    t = CTRL.read_text(encoding="utf-8-sig")
    assert "Resolve-BobiverseServiceScmScript -ScriptsDir $PSScriptRoot" in t


def test_fr11427_import_dotsource_publishes_global_get_airc_service_state():
    """function:global: lives in PublishGlobal (FR #11411), not inside Import-BobiverseAircFleetServiceControl."""
    t = COMMON.read_text(encoding="utf-8-sig")
    pub_start = t.index("function Import-BobiverseAircFleetControlPublishGlobal")
    pub_end = t.index("function Import-BobiverseAircFleetServiceControl", pub_start)
    assert "function:global:" in t[pub_start:pub_end]
    block = _block(t, "Import-BobiverseAircFleetServiceControl", "function Get-BobiverseAircFleetServiceState")
    assert ". $ctrl" in block
    assert "Import-BobiverseAircFleetControlPublishGlobal" in block
    state_block = _block(t, "Get-BobiverseAircFleetServiceState", "function Get-BobiverseAircFleetServiceObject")
    assert "Get-AircServiceState" in state_block


def test_fr11427_control_dot_source_guard_before_status_exit():
    """Dot-source during Install-Airc must not run default status branch (1603 / missing Get-AircServiceState)."""
    t = CTRL.read_text(encoding="utf-8-sig")
    guard_idx = t.find("MyInvocation.InvocationName")
    assert guard_idx > 0
    assert "-eq '.'" in t[guard_idx : guard_idx + 120] or '-eq "."' in t[guard_idx : guard_idx + 120]
    assert t.index("function Get-AircServiceState") < guard_idx
    switch_idx = t.find("$act = $Action.ToLowerInvariant()")
    assert switch_idx > guard_idx
    assert not re.search(r"switch\s*\(\s*\$act\s*\)", t[:guard_idx])