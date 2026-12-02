"""FR #11992: NSSM service wrappers (Start-Bob.ps1) must survive silent watchdog."""
from __future__ import annotations

import silent_process_watchdog as spw


def test_service_launcher_exempt_start_bob():
    cmd = (
        r'"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
        r'C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo '
        r'-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk'
    )
    assert spw.bobiverse_service_launch_exempt(cmd) is True


def test_service_launcher_exempt_forward_slash():
    cmd = "powershell.exe -File C:/ai/bob/scripts/Start-Bob.ps1"
    assert spw.bobiverse_service_launch_exempt(cmd) is True


def test_service_launcher_exempt_sibling_products():
    for name in (
        "Start-Jeeves.ps1",
        "Start-AircConsole.ps1",
        "Start-AircConsole-Fleet.ps1",
        "Start-BobCallbackSupervised.ps1",
    ):
        assert spw.bobiverse_service_launch_exempt(f"powershell -File C:\\ai\\jeeves\\scripts\\{name}") is True


def test_service_launcher_exempt_fleet_not_substring_of_console():
    """FR #1545 legacy NSSM AppParameters; not matched by start-aircconsole.ps1 alone."""
    cmd = r"powershell -File C:\ai\airc\scripts\Start-AircConsole-Fleet.ps1 -ServiceMode"
    assert spw.bobiverse_service_launch_exempt(cmd) is True


def test_service_launcher_exempt_rejects_unrelated_ps1():
    assert spw.bobiverse_service_launch_exempt(r"powershell -File C:\Temp\wedged.ps1") is False


def test_start_bob_not_reaped_while_syncing():
    clock = [0.0]
    cmd = (
        r'powershell.exe -NoProfile -File C:\ai\bob\scripts\Start-Bob.ps1 '
        r'-MachineId flamingo'
    )
    proc = spw.ProcessRow(pid=47892, name="powershell.exe", cmdline=cmd)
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