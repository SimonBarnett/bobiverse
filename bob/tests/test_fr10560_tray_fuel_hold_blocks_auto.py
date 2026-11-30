"""FR #10560: tip tray must not auto-start seats when bridge fuel-hold is set.

Honour seat_target=0 and paired max_workers_per_machine=0 before empty-online /
under-cap fill (fail-closed after tray restart). empty-online.disabled still blocks auto.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

START = ROOT / "bob" / "tray" / "tools" / "BobTrayStartWorker.ps1"
WATCH = ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
TRAY = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"
WIN = pytest.mark.skipif(sys.platform != "win32", reason="tray PowerShell")


def _ps(tmp_path: Path, body: str, timeout: int = 90) -> str:
    f = tmp_path / "t.ps1"
    f.write_text(body, encoding="utf-8-sig")
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(f)],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    return (r.stdout or "") + (r.stderr or "")


def test_fr10560_source_pins_bridge_gate_and_auto_block_helper():
    start = START.read_text(encoding="utf-8")
    watch = WATCH.read_text(encoding="utf-8")
    tray = TRAY.read_text(encoding="utf-8")
    assert "function Get-BobTrayBridgeHome" in start
    assert "function Get-BobTrayBridgeConfig" in start
    assert "function Test-BobTrayBlocksAutoSeatStart" in start
    assert "function Test-BobTrayFuelHoldDisabled" in start
    assert "fuel-hold.disabled" in start
    assert "FR #10560" in start
    assert "Test-BobTrayBlocksAutoSeatStart" in watch
    assert "auto-seat-blocked" in start
    assert "empty-online skip: auto seats blocked bridge=" in watch
    assert "suppressAutoIntervene" in watch
    assert "SeatsOff()" in tray
    assert "FR #10560" in start


@WIN
def test_fr10560_both_bridge_zeros_seats_off(tmp_path: Path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(
        json.dumps({"seat_target": 0, "max_workers_per_machine": 0, "profiles": {}}),
        encoding="utf-8",
    )
    out = _ps(
        tmp_path,
        rf"""
$env:BOB_BRIDGE_HOME = '{bridge.as_posix()}'
. '{START.as_posix()}'
Write-Output ((Test-BobTraySeatsOff), (Get-BobTraySeatTarget))
""",
    )
    assert "True" in out.splitlines()[0] or out.strip().startswith("True")


@WIN
def test_fr10560_max_workers_zero_without_seat_target_not_off(tmp_path: Path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(
        json.dumps({"max_workers_per_machine": 0, "profiles": {}}),
        encoding="utf-8",
    )
    out = _ps(
        tmp_path,
        rf"""
$env:BOB_BRIDGE_HOME = '{bridge.as_posix()}'
. '{START.as_posix()}'
Write-Output ((Test-BobTraySeatsOff), (Test-BobTrayBlocksAutoSeatStart -Root '{tmp_path.as_posix()}'))
""",
    )
    line = out.strip().splitlines()[-1]
    assert "False" in line


@WIN
def test_fr10560_empty_online_disabled_blocks_auto_without_seats_off(tmp_path: Path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"profiles": {}}), encoding="utf-8")
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    (sw / "empty-online.disabled").write_text("hold\n", encoding="utf-8")
    out = _ps(
        tmp_path,
        rf"""
$env:BOB_BRIDGE_HOME = '{bridge.as_posix()}'
. '{START.as_posix()}'
Write-Output ((Test-BobTraySeatsOff), (Test-BobTrayBlocksAutoSeatStart -Root '{tmp_path.as_posix()}'))
""",
    )
    line = out.strip().splitlines()[-1]
    assert "False True" in line or line.endswith("True")


@WIN
def test_fr10560_fill_count_zero_when_seats_off(tmp_path: Path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    out = _ps(
        tmp_path,
        rf"""
$env:BOB_BRIDGE_HOME = '{bridge.as_posix()}'
. '{START.as_posix()}'
$n = Get-BobTrayEmptyOnlineFillCount -LiveAgents 0 -PendingReqs 0 -SeatsOff $true -Cooldown $false -Cap 2 -Disabled $false
Write-Output $n
""",
    )
    assert out.strip().splitlines()[-1].strip() == "0"


@WIN
def test_fr10560_fuel_hold_disabled_blocks_auto(tmp_path: Path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"profiles": {}}), encoding="utf-8")
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    (sw / "fuel-hold.disabled").write_text("operator fuel-hold\n", encoding="utf-8")
    out = _ps(
        tmp_path,
        rf"""
$env:BOB_BRIDGE_HOME = '{bridge.as_posix()}'
. '{START.as_posix()}'
Write-Output ((Test-BobTraySeatsOff), (Test-BobTrayBlocksAutoSeatStart -Root '{tmp_path.as_posix()}'))
""",
    )
    line = out.strip().splitlines()[-1]
    assert "False True" in line or line.endswith("True")


def test_fr10560_online_zero_workers_skips_seat_target_zero():
    from pathlib import Path as P

    sys.path.insert(0, str(ROOT / "jeeves" / "tools" / "monitor"))
    import online_zero_workers as ozw  # noqa: WPS433

    machines = {
        "flamingo": {"online": True, "seat_target": 0, "workers": []},
        "marchhare": {"online": True, "workers": []},
    }
    out = ozw.collect_online_zero_machines(machines, 3)
    assert len(out) == 1
    assert out[0]["machine"] == "marchhare"