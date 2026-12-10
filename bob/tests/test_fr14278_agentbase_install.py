# -*- coding: utf-8 -*-
"""FR #14278: agentBase.dll and agentBase-cli beside every fleet agent in pack/install layout."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import shutil

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACK = ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
BUILD = ROOT / "common" / "scripts" / "Build-AgentBase.ps1"
RUNTIME = (
    "agentBase.dll",
    "agentBase-cli.exe",
    "agentBase-cli.dll",
    "agentBase-cli.deps.json",
    "agentBase-cli.runtimeconfig.json",
)
WIN = pytest.mark.skipif(sys.platform != "win32" or not shutil.which("powershell"), reason="needs Windows PowerShell")


def test_fr14278_pack_pins_agentbase_beside_agents():
    pack = PACK.read_text(encoding="utf-8-sig")
    common = COMMON.read_text(encoding="utf-8-sig")
    assert "14278" in pack
    assert "Install-BobiverseAgentBaseBesideAgents" in pack
    assert "Assert-BobiverseAgentBaseBesideAgents" in pack
    assert "SkipAgentBase" in pack
    assert "Get-BobiverseSparseCheckoutPaths" in common
    assert "/agentBase/" in common
    assert "Copy-BobiverseAgentBaseBesideAgents" in common
    assert BUILD.is_file()


@WIN
def test_fr14278_copy_beside_agents_and_assert_missing(tmp_path: Path):
    root = tmp_path / "stage"
    for rel, exe in (
        ("worker", "bob-worker.exe"),
        ("plan", "PlanAgent.exe"),
        ("priority", "PriorityAgent.exe"),
        ("jeeves", "JeevesAgent.exe"),
        ("vendor/plan", "PlanAgent.exe"),
        ("vendor/priority", "PriorityAgent.exe"),
        ("vendor/jeeves", "JeevesAgent.exe"),
    ):
        d = root / rel.replace("/", "\\")
        d.mkdir(parents=True)
        (d / exe).write_bytes(b"MZ-agent-stub\n")
    ps = f"""
. '{COMMON}'
$pub = '{tmp_path / "pub"}'
& '{BUILD}' -RepoRoot '{ROOT}' -OutDir $pub | Out-Null
$r = Copy-BobiverseAgentBaseBesideAgents -Root '{root}' -PublishDir $pub -Require
if (-not $r.ok) {{ throw 'copy failed' }}
Assert-BobiverseAgentBaseBesideAgents -Root '{root}' -Require | Out-Null
Remove-Item -LiteralPath (Join-Path '{root}' 'plan\\agentBase.dll') -Force
$caught = $false
try {{
  Assert-BobiverseAgentBaseBesideAgents -Root '{root}' -Require | Out-Null
}} catch {{
  $caught = $true
}}
if (-not $caught) {{ throw 'Assert-BobiverseAgentBaseBesideAgents must fail when plan agentBase.dll is removed' }}
exit 0
"""
    run = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]


def _write_mz_stub(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ")


@WIN
def test_fr14278_pack_bob_stage_includes_agentbase(tmp_path: Path):
    out = tmp_path / "dist"
    tray_art = tmp_path / "tray-art"
    status_art = tmp_path / "status-art"
    watcher_art = tmp_path / "watcher-art"
    for d, names in (
        (tray_art, ("bob-tray.exe", "bob-about.exe")),
        (status_art, ("bob-status.exe",)),
        (watcher_art, ("Watch-AgentHealth.exe",)),
    ):
        for name in names:
            _write_mz_stub(d / name)
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(PACK),
        "-Product",
        "bob",
        "-SkipMsi",
        "-KeepStage",
        "-SkipWorkerExe",
        "-SkipEarExe",
        "-SkipJeevesExe",
        "-SkipAircExe",
        "-SkipAircNetworkInstallerExe",
        "-SkipWatcherExe",
        "-SkipPlanAgentExe",
        "-SkipPriorityExe",
        "-SkipJeevesAgentExe",
        "-TrayArtifactDir",
        str(tray_art),
        "-StatusArtifactDir",
        str(status_art),
        "-WatcherArtifactDir",
        str(watcher_art),
        "-OutDir",
        str(out),
    ]
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stdout[-2500:] + run.stderr[-2500:]
    ver_path = ROOT / "common" / "VERSION"
    if not ver_path.is_file():
        ver_path = ROOT / "src" / "VERSION"
    ver = ver_path.read_text(encoding="utf-8-sig").strip()
    stage = out / f"bob-{ver}"
    assert stage.is_dir()
    for rel in ("plan", "priority", "jeeves", "vendor\\plan", "vendor\\priority", "vendor\\jeeves"):
        for name in RUNTIME:
            p = stage / rel / name
            assert p.is_file(), p