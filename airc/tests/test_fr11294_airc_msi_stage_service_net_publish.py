"""FR #11294: airc MSI stages full airc-service-net publish dir (not exe alone)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

PACK = ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
HIDE = ROOT / "common" / "scripts" / "Set-BobiverseAircServicesMscHide.ps1"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def test_fr11294_pack_copies_service_net_publish_directory():
    pack = _t(PACK)
    start = pack.index("# FR #11052 AIRC-CS-07")
    window = pack[start : start + 2800]
    assert "PublishSingleFile=false" in _t(ROOT / "airc" / "scripts" / "Build-AircServiceNet.ps1")
    assert "Get-ChildItem" in window or "Copy-Item" in window
    assert "hostfxr.dll" in window
    assert "publish" in window.lower()
    assert "Split-Path -Parent $svcNetExe" in window or "airc-service-net-publish" in window
    assert "$svcDest = Join-Path $aircExeDir 'airc-service-net.exe'" not in window


def test_fr11294_pack_fail_closed_hostfxr_and_hide_before_heat():
    pack = _t(PACK)
    assert "Assert-BobiverseAircStageBeforeHeat" in pack or "hostfxr.dll" in pack
    assert "Set-BobiverseAircServicesMscHide.ps1" in pack
    assert "FR #11294" in pack
    assert HIDE.is_file()
    heat_idx = pack.index("function Build-Msi")
    build = pack[heat_idx : heat_idx + 8000]
    assert "Assert-BobiverseAircStageBeforeHeat" in build or (
        "hostfxr.dll" in build and "before heat" in build.lower()
    )


def test_fr11294_pack_staging_fail_closed_on_missing_hostfxr_after_copy():
    pack = _t(PACK)
    assert "publish directory is empty (FR #11294)" in pack
    assert "hostfxr.dll missing after publish copy (FR #11294)" in pack


def test_fr11294_build_msi_wires_pre_heat_assert_before_heat():
    """Build-Msi must call Assert-BobiverseAircStageBeforeHeat before heat for airc only."""
    pack = _t(PACK)
    idx = pack.index("function Build-Msi")
    window = pack[idx : idx + 5000]
    wire = "if ($Name -eq 'airc') { Assert-BobiverseAircStageBeforeHeat -Stage $Stage }"
    assert wire in window
    assert_pos = window.index("Assert-BobiverseAircStageBeforeHeat")
    heat_pos = window.index("& $heat dir")
    assert assert_pos < heat_pos