"""FR #12324: marchhare pid 16628 — ps-script after #12303 sync recompile landed on main."""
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
SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12324 (pid 16628, marchhare).
MARCHHARE_PS_SCRIPT_12324 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"C:\Users\ADMINI~1\AppData\Local\Temp\ps-script-"
    r"de069cce-1d25-4261-9cd7-857201d8d576.ps1"
)


def test_fr12324_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 16628 (marchhare)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12324_cmdline_is_resident_waiter_python():
    assert spw.resident_waiter(MARCHHARE_PS_SCRIPT_12324) is True


def test_fr12324_tray_reaper_declares_resident_waiter_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "12250" in t
    assert "ps-script-" in t


def test_fr12324_sync_still_recompiles_tray_before_fr12061_forcenew():
    t = SYNC.read_text(encoding="utf-8")
    assert "FR #12303" in t
    needle = "FR #12303: ResidentWaiter lives"
    start = t.index(needle)
    block = t[start : start + 4200]
    assert "Build-BobDialogs" in block


def test_fr12324_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12250" in rsr.CLOSE_COMMENT
    assert "FR #12303" in rsr.CLOSE_COMMENT
    assert "FR #12324" in rsr.CLOSE_COMMENT
    assert "FR #12322" in rsr.CLOSE_COMMENT
    assert "16628" in rsr.CLOSE_COMMENT