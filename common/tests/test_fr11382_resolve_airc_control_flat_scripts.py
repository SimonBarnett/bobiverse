"""FR #11382: flat scripts union must resolve Invoke-AircServiceControl beside Common (t773u)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"


def test_fr11382_resolve_airc_control_includes_flat_scripts_candidate():
    t = COMMON.read_text(encoding="utf-8")
    assert "Resolve-BobiverseAircServiceControlScript" in t
    block_start = t.index("function Resolve-BobiverseAircServiceControlScript")
    block_end = t.index("function Import-BobiverseAircFleetServiceControl", block_start)
    block = t[block_start:block_end]
    assert "11382" in block or "Invoke-AircServiceControl.ps1" in block
    assert (
        "Join-Path $PSScriptRoot 'Invoke-AircServiceControl.ps1'" in block
        or 'Join-Path $PSScriptRoot "Invoke-AircServiceControl.ps1"' in block
    ), "flat MSI/stage scripts dir must be tried before split-repo airc\\scripts path"


def test_fr11382_flat_candidate_before_split_airc_scripts_path():
    t = COMMON.read_text(encoding="utf-8")
    block_start = t.index("function Resolve-BobiverseAircServiceControlScript")
    block_end = t.index("function Import-BobiverseAircFleetServiceControl", block_start)
    block = t[block_start:block_end]
    flat = "Join-Path $PSScriptRoot 'Invoke-AircServiceControl.ps1'"
    split = "Join-Path $PSScriptRoot '..\\airc\\scripts\\Invoke-AircServiceControl.ps1'"
    assert flat in block and split in block
    assert block.index(flat) < block.index(split), "flat co-located helper must win before ..\\airc\\scripts probe"