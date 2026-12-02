"""FR #12507: flamingo pid 45264 — D:\\Temp ps-script receipt (resident_waiter on main)."""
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

# Intake cmdline from SimonBarnett/bobiverse#12507 (pid 45264, flamingo).
FLAMINGO_PS_SCRIPT_12507 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"D:\Temp\ps-script-3ee6d8f8-b5bb-45ea-844e-cac475621e22.ps1"
)


def test_fr12507_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 45264 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12507_cmdline_is_resident_waiter_python():
    assert spw.resident_waiter(FLAMINGO_PS_SCRIPT_12507) is True


def test_fr12507_tray_reaper_declares_resident_waiter_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "ps-script-" in t


def test_fr12507_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12250" in rsr.CLOSE_COMMENT
    assert "FR #12507" in rsr.CLOSE_COMMENT
    assert "45264" in rsr.CLOSE_COMMENT
    assert "flamingo" in rsr.CLOSE_COMMENT