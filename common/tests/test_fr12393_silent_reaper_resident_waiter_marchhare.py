"""FR #12393: marchhare pid 11488 — ps-script before #12303 tray recompile on host."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import gitclaim  # noqa: E402
import silent_process_watchdog as spw  # noqa: E402

from repo_layout import REPO

REAPER = REPO / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"

# Intake cmdline from SimonBarnett/bobiverse#12393 (pid 11488, marchhare).
MARCHHARE_PS_SCRIPT_12393 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"C:\Users\ADMINI~1\AppData\Local\Temp\ps-script-"
    r"777bb951-f741-496f-87bc-dd18667a864f.ps1"
)


def test_fr12393_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 11488 (marchhare)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12393_cmdline_is_resident_waiter_python():
    assert spw.resident_waiter(MARCHHARE_PS_SCRIPT_12393) is True


def test_fr12393_tray_reaper_declares_resident_waiter_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "ps-script-" in t


def test_fr12393_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12303" in rsr.CLOSE_COMMENT
    assert "FR #12393" in rsr.CLOSE_COMMENT
    assert "11488" in rsr.CLOSE_COMMENT