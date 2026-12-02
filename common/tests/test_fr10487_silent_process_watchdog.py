"""FR #10487: live watchdog reaps silent git/python/powershell/dotnet without a new shell."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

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


def test_fr10487_module_pins_constants():
    spw = _must_import()
    assert spw.TICK_INTERVAL_S == 30.0
    assert spw.SILENT_THRESHOLD_S == 180.0
    names = {n.lower() for n in spw.WATCH_EXE_NAMES}
    assert "git.exe" in names
    assert "powershell.exe" in names
    assert "python.exe" in names
    assert "dotnet.exe" in names
    assert "FR #10487" in MOD.read_text(encoding="utf-8")


def test_fr10487_frozen_log_is_reaped_after_threshold(monkeypatch, tmp_path: Path):
    spw = _must_import()
    log = tmp_path / "stuck.log"
    log.write_text("line1\n", encoding="utf-8")
    clock = [1000.0]

    def now() -> float:
        return clock[0]

    proc = spw.ProcessRow(pid=4242, name="git.exe", cmdline=f'git.exe status > "{log}"')

    def list_procs():
        return [proc]

    def activity(_pid: int):
        return spw.ActivityFingerprint(cpu_ticks=100, io_total=50)

    def log_stat(_pid: int, _cmdline: str):
        return log.stat().st_size

    kills: list[int] = []
    intakes: list[str] = []

    def kill(pid: int) -> bool:
        kills.append(pid)
        return True

    def file_intake(_pid: int, body: str) -> None:
        intakes.append(body)

    wd = spw.SilentProcessWatchdog(
        spare_pids={1},
        list_procs=list_procs,
        read_activity=activity,
        log_size=log_stat,
        kill_tree=kill,
        file_intake=file_intake,
        clock=now,
    )
    # First tick: arm tracking, not reap.
    wd.tick(force=True)
    assert kills == []
    # 181s later with frozen log and frozen cpu/io -> reap.
    clock[0] += 181.0
    wd.tick(force=True)
    assert kills == [4242]
    assert len(intakes) == 1
    assert "stuck.log" in intakes[0] or "line1" in intakes[0]


def test_fr10487_log_growth_keeps_process(monkeypatch, tmp_path: Path):
    spw = _must_import()
    log = tmp_path / "alive.log"
    log.write_text("a", encoding="utf-8")
    clock = [2000.0]

    def now() -> float:
        return clock[0]

    proc = spw.ProcessRow(pid=5150, name="python.exe", cmdline="python.exe -u script.py")

    def list_procs():
        return [proc]

    cpu = [10]

    def activity(_pid: int):
        return spw.ActivityFingerprint(cpu_ticks=cpu[0], io_total=20)

    def log_stat(_pid: int, _cmdline: str):
        return log.stat().st_size

    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=list_procs,
        read_activity=activity,
        log_size=log_stat,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=now,
    )
    wd.tick(force=True)
    clock[0] += 90.0
    log.write_bytes(log.read_bytes() + b"b")  # grew
    wd.tick(force=True)
    clock[0] += 120.0
    wd.tick(force=True)
    assert kills == []


def test_fr10487_intake_body_contains_log_tail(tmp_path: Path):
    spw = _must_import()
    log = tmp_path / "tail.log"
    log.write_text("alpha\nbeta\ngamma\n", encoding="utf-8")
    body = spw.format_intake_body(
        pid=99,
        name="dotnet.exe",
        cmdline="dotnet build",
        log_path=log,
        machine="flamingo",
    )
    assert "tail" in body.lower() or "gamma" in body
    assert "FR #10487" in body


def test_fr10487_spare_pid_never_reaped():
    spw = _must_import()
    clock = [0.0]
    proc = spw.ProcessRow(pid=7, name="powershell.exe", cmdline="")

    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids={7},
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(0, 0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    clock[0] += 500.0
    wd.tick(force=True)
    assert kills == []