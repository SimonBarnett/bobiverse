"""Do not reap idle fleet starters or agent-host shells."""
from __future__ import annotations

import importlib.util
import sys

from repo_layout import ROOT

MOD = ROOT / "common" / "scripts" / "silent_process_watchdog.py"


def _must_import():
    spec = importlib.util.spec_from_file_location("silent_process_watchdog", MOD)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    sys.modules["silent_process_watchdog"] = mod
    spec.loader.exec_module(mod)
    return mod


def _silent_tick(spw, cmdline: str, name: str = "powershell.exe"):
    clock = [0.0]
    proc = spw.ProcessRow(pid=4242, name=name, cmdline=cmdline)
    kills: list[int] = []
    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _pid: spw.ActivityFingerprint(0, 0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 500.0
    wd.tick(force=True)
    return kills


def test_start_bob_and_agent_shell_are_not_reaped():
    spw = _must_import()
    start_bob = (
        '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
        r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo"
    )
    agent = (
        r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
        r"-File C:\Users\ADMINI~1\AppData\Local\Temp\ps-script-"
        r"078e0d8b-00e4-44b0-8b69-17204768efd4.ps1"
    )
    assert _silent_tick(spw, start_bob) == []
    assert _silent_tick(spw, agent) == []


def test_wedged_git_powershell_is_still_reaped():
    spw = _must_import()
    kills = _silent_tick(spw, "powershell.exe -Command git fetch origin")
    assert kills == [4242]
