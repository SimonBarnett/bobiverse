"""FR #12752: flamingo pid 29196 — D:\\Temp ps-script cloud seat tool shell silent reap receipt."""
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

# Intake cmdline from SimonBarnett/bobiverse#12752 (pid 29196, flamingo seat).
FLAMINGO_PS_SCRIPT_12752 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"D:\Temp\ps-script-ab4a2795-d7c2-4787-88c6-74fcc68c1018.ps1"
)


def test_fr12752_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 29196 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12752_cmdline_is_resident_waiter_not_cloud_worktree_path():
    assert spw.resident_waiter(FLAMINGO_PS_SCRIPT_12752) is True
    assert spw.cloud_worktree_shop_seat_exempt(FLAMINGO_PS_SCRIPT_12752) is False


def test_fr12752_idle_agent_ps_script_host_not_reaped():
    clock = [0.0]
    proc = spw.ProcessRow(pid=29196, name="powershell.exe", cmdline=FLAMINGO_PS_SCRIPT_12752)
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


def test_fr12752_tray_reaper_declares_resident_waiter_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "ps-script-" in t
    assert "12654" in t


def test_fr12752_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12752" in rsr.CLOSE_COMMENT
    assert "29196" in rsr.CLOSE_COMMENT
    assert "flamingo" in rsr.CLOSE_COMMENT.lower()


def test_fr12752_reap_silent_close_comment_preserves_fr12126_settle_pin():
    import reap_silent_receipt as rsr

    assert "FR #12126 pid 47472" in rsr.CLOSE_COMMENT