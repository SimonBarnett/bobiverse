"""FR #11953: Start-Bob.ps1 and fleet service launchers must survive silent watchdog."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import silent_process_watchdog as spw

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"

FLAMINGO_START_BOB = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_bobiverse_service_launch_exempt_includes_fleet_tray():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB) is True
    assert spw.bobiverse_service_launch_exempt(
        "powershell.exe -File C:/ai/jeeves/scripts/Start-Jeeves.ps1"
    ) is True
    assert spw.bobiverse_service_launch_exempt(
        r"powershell.exe -File C:\ai\bob\tools\Start-BobFleetTray.ps1"
    ) is True
    assert spw.bobiverse_service_launch_exempt("powershell.exe -File C:\\Temp\\other.ps1") is False


def test_start_bob_powershell_not_reaped_by_watchdog():
    clock = [0.0]
    proc = spw.ProcessRow(pid=23276, name="powershell.exe", cmdline=FLAMINGO_START_BOB)
    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(0, 0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 500.0
    wd.tick(force=True)
    assert kills == []


def test_tray_reaper_exempts_fleet_and_cloud_launch():
    t = REAPER.read_text(encoding="utf-8")
    assert "BobiverseServiceLaunchExempt" in t
    assert "CloudSeatLaunchExempt" in t
    assert "SilentReapExempt" in t
    assert "start-bobfleettray.ps1" in t
    assert "start-bob.ps1" in t
    assert "cloud-seats" in t