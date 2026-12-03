"""FR #11717: do not reap when only the image name is visible (toolhelp/WMI gap)."""
from __future__ import annotations

from pathlib import Path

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


def test_fr11717_cmdline_degraded_detects_image_only():
    spw = _must_import()
    assert spw.cmdline_degraded("git.exe", "git.exe") is True
    assert spw.cmdline_degraded("GIT.EXE", "git.exe") is True
    assert spw.cmdline_degraded("git.exe status", "git.exe") is False
    assert spw.cmdline_degraded("", "git.exe") is True


def test_fr11717_degraded_cmdline_never_reaped_without_log():
    spw = _must_import()
    clock = [0.0]
    proc = spw.ProcessRow(pid=10884, name="git.exe", cmdline="git.exe")

    def activity(_pid: int):
        return spw.ActivityFingerprint(cpu_ticks=0, io_total=0)

    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=activity,
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 500.0
    wd.tick(force=True)
    assert kills == []


def test_fr11717_start_bob_and_idle_powershell_not_reaped():
    """No redirected log is not a wedge. Start-Bob.ps1 waits on IRC with no CPU."""
    spw = _must_import()
    clock = [0.0]
    cmd = (
        '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
        r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo"
    )
    proc = spw.ProcessRow(pid=34488, name="powershell.exe", cmdline=cmd)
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


def test_fr11717_kill_tree_requires_taskkill_success(monkeypatch):
    spw = _must_import()
    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        calls.append(list(argv))

        class R:
            returncode = 1

        return R()

    monkeypatch.setattr(spw.subprocess, "run", fake_run)
    assert spw.kill_tree_default(9999) is False
    assert calls