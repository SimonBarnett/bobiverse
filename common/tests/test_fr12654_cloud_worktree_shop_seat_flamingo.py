"""FR #12654: flamingo pid 45992 — cloud-worktrees Cursor shop seat silent reap receipt."""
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

# Intake cmdline from SimonBarnett/bobiverse#12654 (pid 45992, flamingo).
FLAMINGO_CLOUD_AGENT_12654 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-NoProfile -ExecutionPolicy Bypass -File "
    r'"C:\Users\simon\AppData\Local\cursor-agent\cursor-agent.ps1" '
    r"--trust --force --approve-mcps "
    r"--workspace C:\ai\cloud-worktrees\flamingo-cloud1-12652 "
    r"-- flamingo-cloud1: MRB SimonBarnett/bobiverse#12652"
)


def test_fr12654_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 45992 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12654_cmdline_is_resident_waiter_and_cloud_worktree_exempt():
    assert spw.resident_waiter(FLAMINGO_CLOUD_AGENT_12654) is True
    assert spw.cloud_worktree_shop_seat_exempt(FLAMINGO_CLOUD_AGENT_12654) is True


def test_fr12654_cloud_worktree_exempt_rejects_unrelated_powershell():
    assert spw.cloud_worktree_shop_seat_exempt("powershell.exe -Command Write-Host hi") is False


def test_fr12654_idle_cloud_agent_not_reaped():
    clock = [0.0]
    proc = spw.ProcessRow(pid=45992, name="powershell.exe", cmdline=FLAMINGO_CLOUD_AGENT_12654)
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


def test_fr12654_tray_reaper_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "CloudWorktreeShopSeatExempt" in t
    assert "cloud-worktrees" in t
    assert "12654" in t


def test_fr12654_reap_silent_close_comment_cites_exempt():
    import reap_silent_receipt as rsr

    assert "FR #12654" in rsr.CLOSE_COMMENT
    assert "45992" in rsr.CLOSE_COMMENT