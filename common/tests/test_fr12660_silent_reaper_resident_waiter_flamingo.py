"""FR #12660: flamingo pid 35264 — D:\\Temp ps-script receipt (resident_waiter on main)."""
from __future__ import annotations

import sys
from pathlib import Path

from repo_layout import REPO

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import gitclaim  # noqa: E402
import silent_process_watchdog as spw  # noqa: E402

REAPER = REPO / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"

# Intake cmdline from SimonBarnett/bobiverse#12660 (pid 35264, flamingo).
FLAMINGO_PS_SCRIPT_12660 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"D:\Temp\ps-script-10509c43-bf03-43a7-b3e2-0ae86f11a9e7.ps1"
)


def test_fr12660_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 35264 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12660_cmdline_is_resident_waiter_python():
    assert spw.resident_waiter(FLAMINGO_PS_SCRIPT_12660) is True


def test_fr12660_idle_ps_script_host_not_reaped():
    clock = [0.0]
    proc = spw.ProcessRow(
        pid=35264, name="powershell.exe", cmdline=FLAMINGO_PS_SCRIPT_12660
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


def test_fr12660_tray_reaper_declares_resident_waiter_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "ps-script-" in t


def test_fr12660_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12660" in rsr.CLOSE_COMMENT
    assert "35264" in rsr.CLOSE_COMMENT
    assert "flamingo" in rsr.CLOSE_COMMENT