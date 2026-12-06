"""FR #12839: do not reap watched processes that have no redirected log path."""
from __future__ import annotations

from repo_layout import ROOT

MOD = ROOT / "common" / "scripts" / "silent_process_watchdog.py"


def _must_import():
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("silent_process_watchdog", MOD)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    sys.modules["silent_process_watchdog"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_fr12839_powershell_without_redirect_never_reaped():
    spw = _must_import()
    clock = [0.0]
    proc = spw.ProcessRow(
        pid=12839,
        name="powershell.exe",
        cmdline='powershell.exe -NoProfile -Command "Start-Sleep 99999"',
    )
    kills: list[int] = []
    intakes: list[str] = []
    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(cpu_ticks=0, io_total=0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda _pid, body: intakes.append(body),
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 600.0
    wd.tick(force=True)
    assert kills == []
    assert intakes == []


def test_fr12839_agent_host_ps_script_not_reaped():
    spw = _must_import()
    clock = [0.0]
    cmd = (
        r'"powershell.exe" -File D:\Temp\ps-script-a1b2c3d4-e5f6-7890-abcd-ef1234567890.ps1'
    )
    proc = spw.ProcessRow(pid=12840, name="powershell.exe", cmdline=cmd)
    kills: list[int] = []
    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(cpu_ticks=0, io_total=0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 600.0
    wd.tick(force=True)
    assert kills == []