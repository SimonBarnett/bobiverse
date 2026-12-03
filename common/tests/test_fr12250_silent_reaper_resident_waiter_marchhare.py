"""FR #12250: marchhare pid 2204 — tray reaper must spare agent-host ps-script shells."""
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

# Intake cmdline from SimonBarnett/bobiverse#12250 (pid 2204, marchhare).
MARCHHARE_PS_SCRIPT_12250 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"C:\Users\ADMINI~1\AppData\Local\Temp\ps-script-"
    r"10faf2e8-95bd-4112-bb12-d0f9da6a5615.ps1"
)


def test_fr12250_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 2204 (marchhare)", labels=("via-intake",)
        )
        == "silent_reap_receipt"
    )


def test_fr12250_cmdline_is_resident_waiter_python():
    assert spw.resident_waiter(MARCHHARE_PS_SCRIPT_12250) is True


def test_fr12250_tray_reaper_declares_resident_waiter():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "ResidentWaiterRx" in t
    assert "ps-script-" in t
    assert "12250" in t
    tick = t.index("internal static void Tick()")
    block = t[tick : tick + 3500]
    assert "ResidentWaiter(cmd)" in block


def test_fr12250_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12250" in rsr.CLOSE_COMMENT