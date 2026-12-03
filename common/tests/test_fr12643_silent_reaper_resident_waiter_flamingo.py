"""FR #12643: flamingo pid 35012 — D:\\Temp ps-script receipt (resident_waiter on main)."""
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

# Intake cmdline from SimonBarnett/bobiverse#12643 (pid 35012, flamingo).
FLAMINGO_PS_SCRIPT_12643 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"D:\Temp\ps-script-f13b8351-abed-4003-be39-0b5e8f629fa2.ps1"
)


def test_fr12643_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 35012 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12643_cmdline_is_resident_waiter_python():
    assert spw.resident_waiter(FLAMINGO_PS_SCRIPT_12643) is True


def test_fr12643_tray_reaper_declares_resident_waiter_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "ps-script-" in t


def test_fr12643_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12250" in rsr.CLOSE_COMMENT
    assert "FR #12643" in rsr.CLOSE_COMMENT
    assert "35012" in rsr.CLOSE_COMMENT
    assert "flamingo" in rsr.CLOSE_COMMENT