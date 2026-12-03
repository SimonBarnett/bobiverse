"""FR #12843: marchhare pid 26160 — ps-script host reaped before tray ResidentWaiter parity."""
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

# Intake cmdline from SimonBarnett/bobiverse#12843 (pid 26160, marchhare).
MARCHHARE_PS_SCRIPT_12843 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"C:\Users\ADMINI~1\AppData\Local\Temp\ps-script-"
    r"97a9624b-ea8a-45f1-a6b9-64ce4a6a7fb3.ps1"
)


def test_fr12843_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 26160 (marchhare)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12843_cmdline_is_resident_waiter_python():
    assert spw.resident_waiter(MARCHHARE_PS_SCRIPT_12843) is True


def test_fr12843_tray_reaper_declares_resident_waiter_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "12250" in t
    assert "ps-script-" in t


def test_fr12843_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12250" in rsr.CLOSE_COMMENT
    assert "FR #12843" in rsr.CLOSE_COMMENT
    assert "26160" in rsr.CLOSE_COMMENT