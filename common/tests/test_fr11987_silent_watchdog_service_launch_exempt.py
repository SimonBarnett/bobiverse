"""FR #11987: silent watchdog must not reap NSSM Start-Bob / Start-Jeeves wrappers."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import silent_process_watchdog as spw

FLAMINGO_START_BOB = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_bobiverse_service_launch_exempt_start_bob_flamingo():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB) is True
    assert spw.bobiverse_service_launch_exempt("powershell.exe -File C:\\Temp\\other.ps1") is False


def test_start_bob_powershell_not_reaped_while_blocking_on_ear():
    clock = [0.0]
    proc = spw.ProcessRow(
        pid=38388,
        name="powershell.exe",
        cmdline=FLAMINGO_START_BOB,
    )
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


def test_service_wrapper_names_include_jeeves_and_supervised():
    assert spw.bobiverse_service_launch_exempt(
        r"powershell -File C:\ai\jeeves\scripts\Start-Jeeves.ps1"
    )
    assert spw.bobiverse_service_launch_exempt(
        r"powershell -File C:\ai\common\scripts\Start-BobCallbackSupervised.ps1"
    )
    assert spw.bobiverse_service_launch_exempt(
        r"powershell -File C:\ai\bob\tools\Start-BobFleetTray.ps1"
    )