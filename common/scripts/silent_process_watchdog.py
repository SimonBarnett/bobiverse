# -*- coding: utf-8 -*-
"""FR #10487: reap wedged git/python/powershell/dotnet from a live host (no new shell).

Tray (bob-tray.exe) and bob-worker health run ``SilentProcessWatchdog.tick`` on a
~30s cadence. A watched process with no CPU/IO and no log growth for
``SILENT_THRESHOLD_S`` is ``taskkill /T /F`` and one deduped intake is filed with the
log tail when a path is known. ``resident_waiter`` command lines (Start-Bob,
agent-host ``ps-script-*.ps1``, fleet watch loops) are spared.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

import crash_report

TICK_INTERVAL_S = 30.0
SILENT_THRESHOLD_S = 180.0
WATCH_EXE_NAMES = frozenset(
    {
        "git.exe",
        "python.exe",
        "pythonw.exe",
        "powershell.exe",
        "dotnet.exe",
        "vbcscompiler.exe",
        "msbuild.exe",
        "texttransform.exe",
    }
)
_REDIRECT_RX = re.compile(r"(?:^|\s)(?:\d+)?>{1,2}\s*([^\s&]+)")
# Idle on purpose. A wedged git/python/dotnet command line still matches the reap.
_RESIDENT_WAITER_RX = re.compile(
    r"(?i)(?:"
    r"Start-Bob\.ps1"
    r"|ps-script-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.ps1"
    r"|_Watch-GrokTalk\.ps1"
    r"|Watch-Halloy\.ps1"
    r"|arm-next-tick\.ps1"
    r"|watch_bored_push_notify\.ps1"
    r"|launch-cursor\.ps1"
    r"|cursor-agent\.ps1"
    r"|Invoke-JeevesMonitorCheck\.ps1"
    r"|Update-BobTrayDigestPools"
    r")"
)


@dataclass(frozen=True)
class ProcessRow:
    pid: int
    name: str
    cmdline: str


@dataclass(frozen=True)
class ActivityFingerprint:
    cpu_ticks: int
    io_total: int


@dataclass
class _Track:
    cpu: int
    io: int
    log_size: Optional[int]
    quiet_since: float


def format_intake_body(
    *,
    pid: int,
    name: str,
    cmdline: str,
    log_path: Optional[Path],
    machine: str,
) -> str:
    tail = ""
    if log_path and log_path.is_file():
        try:
            data = log_path.read_bytes()
            tail = data[-4000:].decode("utf-8", errors="replace")
        except OSError:
            tail = ""
    tail = crash_report.redact(tail)
    return (
        f"what: silent process reaped by running watchdog (FR #10487)\n"
        f"where: machine=`{machine}` pid=`{pid}` exe=`{name}`\n"
        f"cmdline: {crash_report.redact((cmdline or '')[:500])}\n"
        f"log: {log_path or '-'}\n"
        f"--- log tail ---\n{tail}\n"
        f"---\n_via-intake FR=#10487 silent-process-watchdog_\n"
    )


def resident_waiter(cmdline: str) -> bool:
    """Fleet starters and agent-host shells that sit idle. Do not taskkill them."""
    return _RESIDENT_WAITER_RX.search(cmdline or "") is not None


def cmdline_degraded(cmdline: str, exe_name: str) -> bool:
    """True when Win32 toolhelp/WMI only exposed the image name (FR #11717)."""
    c = (cmdline or "").strip()
    n = (exe_name or "").strip()
    if not c or not n:
        return True
    return c.lower() == n.lower()


def cloud_seat_launch_exempt(cmdline: str) -> bool:
    """Do not reap cloud shop seat launchers (FR #11874).

    Session schtasks run ``powershell -File ...\\cloud-seats\\...\\run.ps1`` or
    ``launch-cursor.ps1`` without a cmd redirect. The tray watchdog otherwise
    treats them as wedged and kills the seat before agent.cmd starts.
    """
    low = (cmdline or "").lower().replace("/", "\\")
    if "cloud-seats" not in low:
        return False
    return "run.ps1" in low or "launch-cursor.ps1" in low


def cloud_worktree_shop_seat_exempt(cmdline: str) -> bool:
    """Do not reap ircBob cloud shop seats in ``cloud-worktrees`` job dirs (FR #12654).

    Cursor cloud seats pass ``--workspace C:\\ai\\cloud-worktrees\\<nick>-<n>`` and can
    sit with no stdout or CPU for several minutes while the model runs. The live
    watchdog otherwise files a ``reap: silent`` intake (flamingo pid 45992).
    """
    low = (cmdline or "").lower().replace("/", "\\")
    if "cloud-worktrees" not in low:
        return False
    if "--workspace" in low or "cursor-agent" in low or "launch-cursor.ps1" in low:
        return True
    return False


_SERVICE_WRAPPER_SCRIPTS = (
    "start-bob.ps1",
    "start-jeeves.ps1",
    "start-aircconsole.ps1",
    "start-aircconsole-fleet.ps1",
    "start-bobcallbacksupervised.ps1",
    "start-bobfleettray.ps1",
)


def bobiverse_service_launch_exempt(cmdline: str) -> bool:
    """Do not reap NSSM service PowerShell wrappers (FR #11987 / #11992 / #11953).

    Start-* wrappers can sit quiet for minutes during out-of-process git sync
    (FR #9508) with no stdout redirect for the watchdog to observe.
    """
    low = (cmdline or "").lower().replace("/", "\\")
    return any(name in low for name in _SERVICE_WRAPPER_SCRIPTS)


def bobiverse_monitor_sleeper_exempt(cmdline: str) -> bool:
    """Do not reap Jeeves monitor keepers that sit quiet on purpose.

    ``arm-next-tick.ps1`` sleeps up to 15 minutes with no log growth until the
    wake (FR #12044 / #12053). ``jeeves-monitor-keep.ps1`` is a hidden
    long-running keeper with an empty log (FR #13770). The watchdog otherwise
    taskkills them and files another ``reap: silent`` comment.
    """
    low = (cmdline or "").lower().replace("/", "\\")
    return "arm-next-tick.ps1" in low or "jeeves-monitor-keep.ps1" in low


def roslyn_vbcs_compiler_server_exempt(cmdline: str, exe_name: str = "") -> bool:
    """Do not reap Roslyn VBCSCompiler build servers (FR #12597).

    ``dotnet exec …\\VBCSCompiler.dll`` and standalone ``vbcscompiler.exe`` sit
    idle with no stdout redirect while MSBuild is between compiles; the watchdog
    otherwise treats them as wedged ``dotnet.exe`` hosts.
    """
    if (exe_name or "").strip().lower() == "vbcscompiler.exe":
        return True
    low = (cmdline or "").lower().replace("/", "\\")
    return "vbcscompiler.dll" in low


def guess_log_path(cmdline: str) -> Optional[Path]:
    text = cmdline or ""
    m = _REDIRECT_RX.search(text)
    if not m:
        return None
    raw = m.group(1).strip().strip('"')
    if not raw or raw in ("nul", "NUL"):
        return None
    try:
        return Path(raw)
    except OSError:
        return None


def _filetime_ticks(h: int, l: int) -> int:
    return (int(h) << 32) | int(l)


def _read_activity_win32(pid: int) -> Optional[ActivityFingerprint]:
    if os.name != "nt":
        return ActivityFingerprint(0, 0)
    try:
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        h = k32.OpenProcess(0x1000 | 0x0400, False, int(pid))
        if not h:
            return None
        try:
            class IOC(ctypes.Structure):
                _fields_ = [
                    ("ro", ctypes.c_ulonglong),
                    ("wo", ctypes.c_ulonglong),
                    ("oo", ctypes.c_ulonglong),
                    ("rb", ctypes.c_ulonglong),
                    ("wb", ctypes.c_ulonglong),
                    ("ob", ctypes.c_ulonglong),
                ]

            io = IOC()
            io_total = 0
            if k32.GetProcessIoCounters(h, ctypes.byref(io)):
                io_total = int(io.ro + io.wo + io.rb + io.wb)
            k_, u_ = wintypes.FILETIME(), wintypes.FILETIME()
            c_, e_ = wintypes.FILETIME(), wintypes.FILETIME()
            cpu_ticks = 0
            if k32.GetProcessTimes(
                h, ctypes.byref(c_), ctypes.byref(e_), ctypes.byref(k_), ctypes.byref(u_)
            ):
                cpu_ticks = _filetime_ticks(k_.dwHighDateTime, k_.dwLowDateTime)
                cpu_ticks += _filetime_ticks(u_.dwHighDateTime, u_.dwLowDateTime)
            return ActivityFingerprint(cpu_ticks=cpu_ticks, io_total=io_total)
        finally:
            k32.CloseHandle(int(h))
    except Exception:
        return None


def _toolhelp_rows(*, watch_only: bool) -> list[ProcessRow]:
    if os.name != "nt":
        return []
    try:
        import ctypes
        from ctypes import wintypes

        class PE(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260),
            ]

        spare_short = frozenset({"bob-tray.exe", "bob-ear.exe"})
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        snap = k32.CreateToolhelp32Snapshot(0x2, 0)
        if not snap or snap == wintypes.HANDLE(-1).value:
            return []
        rows: list[ProcessRow] = []
        try:
            pe = PE()
            pe.dwSize = ctypes.sizeof(PE)
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                name = (pe.szExeFile or "").strip()
                low = name.lower()
                if watch_only:
                    if low in WATCH_EXE_NAMES:
                        rows.append(
                            ProcessRow(pid=int(pe.th32ProcessID), name=name, cmdline=name)
                        )
                elif low in spare_short:
                    rows.append(
                        ProcessRow(pid=int(pe.th32ProcessID), name=name, cmdline=name)
                    )
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            k32.CloseHandle(snap)
        return rows
    except Exception:
        return []


def list_watch_processes() -> list[ProcessRow]:
    return _toolhelp_rows(watch_only=True)


def spare_tray_ear_pids() -> set[int]:
    """Never reap live tray / ear processes (FR #10487). Win32 toolhelp only."""
    return {r.pid for r in _toolhelp_rows(watch_only=False)}


def kill_tree_default(pid: int) -> bool:
    if int(pid) <= 4 or int(pid) == os.getpid():
        return False
    try:
        r = subprocess.run(
            ["taskkill", "/PID", str(int(pid)), "/T", "/F"],
            capture_output=True,
            timeout=30,
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
        return r.returncode == 0
    except Exception:
        return False


def file_intake_default(pid: int, body: str) -> None:
    try:
        mid = crash_report.machine_id()
        sig = hashlib.sha256(f"silent-reap|{mid}|{pid}".encode()).hexdigest()[:16]
        crash_report._post_intake(
            f"reap: silent {pid} ({mid})",
            body,
            repo=crash_report.DEFAULT_REPO,
            sig=sig,
            exe="silent-process-watchdog",
        )
    except Exception:
        pass


class SilentProcessWatchdog:
    """In-memory state; one instance per host process (tray or bob-worker)."""

    def __init__(
        self,
        *,
        spare_pids: Iterable[int] = (),
        list_procs: Callable[[], list[ProcessRow]] = list_watch_processes,
        read_activity: Callable[[int], Optional[ActivityFingerprint]] = _read_activity_win32,
        log_size: Callable[[int, str], Optional[int]] = lambda _p, cmd: _log_size(cmd),
        kill_tree: Callable[[int], bool] = kill_tree_default,
        file_intake: Callable[[int, str], None] = file_intake_default,
        clock: Callable[[], float] = time.monotonic,
        tick_s: float = TICK_INTERVAL_S,
        silent_s: float = SILENT_THRESHOLD_S,
    ) -> None:
        self._spare = {int(x) for x in spare_pids}
        self._list_procs = list_procs
        self._read_activity = read_activity
        self._log_size = log_size
        self._kill_tree = kill_tree
        self._file_intake = file_intake
        self._clock = clock
        self._tick_s = float(tick_s)
        self._silent_s = float(silent_s)
        self._track: dict[int, _Track] = {}
        self._last_tick = 0.0

    def tick(self, *, force: bool = False) -> list[int]:
        now = self._clock()
        if not force and self._last_tick and (now - self._last_tick) < self._tick_s:
            return []
        self._last_tick = now
        reaped: list[int] = []
        seen: set[int] = set()
        for row in self._list_procs():
            pid = int(row.pid)
            seen.add(pid)
            if pid in self._spare or resident_waiter(row.cmdline):
                self._track.pop(pid, None)
                continue
            if cloud_seat_launch_exempt(row.cmdline):
                self._track.pop(pid, None)
                continue
            if cloud_worktree_shop_seat_exempt(row.cmdline):
                self._track.pop(pid, None)
                continue
            if bobiverse_service_launch_exempt(row.cmdline):
                self._track.pop(pid, None)
                continue
            if bobiverse_monitor_sleeper_exempt(row.cmdline):
                self._track.pop(pid, None)
                continue
            if roslyn_vbcs_compiler_server_exempt(row.cmdline, row.name):
                self._track.pop(pid, None)
                continue
            act = self._read_activity(pid)
            if act is None:
                continue
            log_sz = self._log_size(pid, row.cmdline)
            tr = self._track.get(pid)
            if tr is None:
                self._track[pid] = _Track(
                    cpu=act.cpu_ticks,
                    io=act.io_total,
                    log_size=log_sz,
                    quiet_since=now,
                )
                continue
            progressed = act.cpu_ticks != tr.cpu or act.io_total != tr.io
            if log_sz is not None and tr.log_size is not None and log_sz != tr.log_size:
                progressed = True
            if progressed:
                tr.cpu, tr.io, tr.log_size, tr.quiet_since = (
                    act.cpu_ticks,
                    act.io_total,
                    log_sz,
                    now,
                )
                continue
            if now - tr.quiet_since >= self._silent_s:
                # A wedge is a frozen redirected log (FR #10487). Idle host
                # shells (Start-Bob.ps1, agent ps1) have no redirect and no CPU;
                # reaping them filed one ``reap: silent <pid>`` per kill.
                log_path = guess_log_path(row.cmdline)
                if log_path is None or cmdline_degraded(row.cmdline, row.name):
                    continue
                body = format_intake_body(
                    pid=pid,
                    name=row.name,
                    cmdline=row.cmdline,
                    log_path=log_path,
                    machine=crash_report.machine_id(),
                )
                if self._kill_tree(pid):
                    self._file_intake(pid, body)
                    reaped.append(pid)
                self._track.pop(pid, None)
        for stale in [p for p in self._track if p not in seen]:
            self._track.pop(stale, None)
        return reaped


def _log_size(cmdline: str) -> Optional[int]:
    path = guess_log_path(cmdline)
    if not path or not path.is_file():
        return None
    try:
        return path.stat().st_size
    except OSError:
        return None


_global_watchdog: Optional[SilentProcessWatchdog] = None


def maybe_tick_global(*, spare: Iterable[int] = ()) -> list[int]:
    """Convenience for bob-worker / tray callers."""
    global _global_watchdog
    if _global_watchdog is None:
        spare_set = {os.getpid(), *{int(x) for x in spare}, *spare_tray_ear_pids()}
        _global_watchdog = SilentProcessWatchdog(spare_pids=spare_set)
    return _global_watchdog.tick()
