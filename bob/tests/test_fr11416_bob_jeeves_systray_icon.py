"""FR #11416: Jeeves shortcuts use vendor JeevesAgent.exe. The systray keeps bob-systray.ico."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
PACK = REPO / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
CS = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
FIXTURE_EXE = REPO / "bob" / "tests" / "fixtures" / "JeevesAgent.exe"
WIN = pytest.mark.skipif(sys.platform != "win32" or not shutil.which("powershell"), reason="needs Windows PowerShell")


def test_fr11416_pack_wires_icon_gate():
    pack = PACK.read_text(encoding="utf-8-sig")
    assert "Assert-BobiverseBobJeevesSystrayIcon" in pack
    assert "SkipJeevesAgentExe" in pack.split("Assert-BobiverseBobJeevesSystrayIcon")[0][-400:]


def test_fr11416_common_has_icon_assert_helpers():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "function Assert-BobiverseBobJeevesSystrayIcon" in text
    assert "function Resolve-BobiverseJeevesVendorIconLocation" in text
    assert "vendor\\jeeves\\JeevesAgent.exe" in text
    assert "Resolve-BobiverseJeevesVendorIconLocation -InstallRoot $InstallRoot" in text
    assert "Resolve-BobiverseTrayIcon -InstallRoot $InstallRoot" in text
    assert "compiled tray NotifyIcon pixels differ" not in text


def test_fr11416_tray_sources_keep_bob_systray_icon():
    cs = CS.read_text(encoding="utf-8-sig")
    assert "TrayVendorIcon" in cs
    assert "--dump-notify-icon" in cs
    assert 'Path.Combine(root, "assets", "bob-systray.ico")' in cs
    watch = WATCH.read_text(encoding="utf-8-sig")
    assert "Get-BobTrayVendorNotifyIcon" in watch
    assert "assets\\bob-systray.ico" in watch
    assert "tray icon vendor\\jeeves\\JeevesAgent.exe" not in watch


@WIN
def test_fr11416_shortcut_specs_point_at_vendor_exe(tmp_path: Path):
    assert FIXTURE_EXE.is_file()
    bob = tmp_path / "bob"
    vendor = bob / "vendor" / "jeeves"
    vendor.mkdir(parents=True)
    shutil.copy(FIXTURE_EXE, vendor / "JeevesAgent.exe")
    (bob / "scripts").mkdir(parents=True)
    (bob / "scripts" / "Start-BobTray.ps1").write_text("# stub\n", encoding="utf-8")
    jeeves = tmp_path / "jeeves"
    (jeeves / "scripts").mkdir(parents=True)
    (jeeves / "scripts" / "Start-JeevesMonitor.ps1").write_text("# stub\n", encoding="utf-8")
    ps1 = tmp_path / "spec.ps1"
    ps1.write_text(
        f"""
. "{COMMON}"
$ErrorActionPreference = 'Stop'
$s = @(Get-BobiverseShortcutSpec -Product bob -InstallRoot '{bob}' -MachineId t -IncludeTray -Icon 'C:\\x\\unused.ico')
$s += @(Get-BobiverseShortcutSpec -Product jeeves -InstallRoot '{jeeves}' -MachineId t -BobInstallRoot '{bob}')
$s | ConvertTo-Json -Compress -Depth 4
""",
        encoding="utf-8-sig",
    )
    run = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    specs = json.loads(run.stdout)
    specs = specs if isinstance(specs, list) else [specs]
    by_name = {s["Name"]: s for s in specs}
    assert "jeevesagent.exe" not in by_name["Start Systray"]["Icon"].lower()
    assert by_name["Start Jeeves Monitor"]["Icon"].lower().endswith("jeevesagent.exe,0")


@WIN
def test_fr11416_assert_gate_passes_minimal_stage(tmp_path: Path):
    """Offline gate: matching tray probe + shortcuts vs fixture JeevesAgent.exe."""
    assert FIXTURE_EXE.is_file()
    stage = tmp_path / "stage"
    for rel in (
        "vendor/jeeves",
        "tools",
        "scripts",
        "jeeves",
    ):
        (stage / rel).mkdir(parents=True)
    shutil.copy(FIXTURE_EXE, stage / "vendor" / "jeeves" / "JeevesAgent.exe")
    shutil.copy(FIXTURE_EXE, stage / "jeeves" / "JeevesAgent.exe")
    (stage / "jeeves" / "JeevesAgent.MANIFEST.json").write_text(
        '{"tag":"test-fixture","repo":"local","asset":"JeevesAgent.exe"}',
        encoding="utf-8",
    )
    (stage / "scripts" / "Start-BobTray.ps1").write_text("# stub\n", encoding="utf-8")
    tray_exe = REPO / "bob" / "tray" / "dialogs" / "bin" / "bob-tray.exe"
    if not tray_exe.is_file():
        pytest.skip("bob-tray.exe not built; run Build-BobDialogs.ps1 -Targets tray")
    shutil.copy(tray_exe, stage / "tools" / "bob-tray.exe")
    ps1 = tmp_path / "gate.ps1"
    ps1.write_text(
        f"""
. "{COMMON}"
$ErrorActionPreference = 'Stop'
Assert-BobiverseBobJeevesSystrayIcon -Stage '{stage}'
""",
        encoding="utf-8-sig",
    )
    run = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "FR #11416 bob jeeves systray icon gate OK" in run.stdout