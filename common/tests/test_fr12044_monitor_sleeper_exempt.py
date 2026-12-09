"""FR #12044 / #12053: monitor arm-next-tick must survive the silent watchdog."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import silent_process_watchdog as spw

FLAMINGO_ARM = (
    '"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" '
    "-NoProfile -ExecutionPolicy Bypass -File "
    r"C:\Users\simon\AppData\Local\Bobiverse\monitor\arm-next-tick.ps1 "
    r"-TickFile C:\Users\simon\AppData\Local\Bobiverse\monitor\next-tick.txt "
    r"-LogFile C:\Users\simon\AppData\Local\Bobiverse\monitor\sleeper.log "
    "-Seconds 300"
)


def test_bobiverse_monitor_sleeper_exempt_arm_next_tick():
    assert spw.bobiverse_monitor_sleeper_exempt(FLAMINGO_ARM) is True
    assert (
        spw.bobiverse_monitor_sleeper_exempt(
            "powershell.exe -File C:/Bobiverse/monitor/arm-next-tick.ps1"
        )
        is True
    )
    assert spw.bobiverse_monitor_sleeper_exempt("powershell.exe -File C:\\Temp\\other.ps1") is False


FLAMINGO_KEEP = (
    '"powershell.exe" -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File '
    r"C:\Users\simon\.grok\long-running-background-tasks\jeeves-monitor-keep.ps1"
)


def test_jeeves_monitor_keep_exempt_fr13770():
    assert spw.bobiverse_monitor_sleeper_exempt(FLAMINGO_KEEP) is True
    assert (
        spw.bobiverse_monitor_sleeper_exempt(
            "powershell.exe -File C:/Users/simon/.grok/long-running-background-tasks/jeeves-monitor-keep.ps1"
        )
        is True
    )


def test_arm_next_tick_powershell_not_reaped_during_sleep():
    clock = [0.0]
    proc = spw.ProcessRow(pid=18980, name="powershell.exe", cmdline=FLAMINGO_ARM)
    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(0, 0),
        log_size=lambda *_: 0,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 500.0
    wd.tick(force=True)
    assert kills == []