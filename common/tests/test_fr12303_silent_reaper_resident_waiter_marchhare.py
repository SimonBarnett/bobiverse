"""FR #12303: marchhare pid 20648 — ps-script after #12250 tray parity without recompiled bob-tray.exe."""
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

# Intake cmdline from SimonBarnett/bobiverse#12303 (pid 20648, marchhare).
MARCHHARE_PS_SCRIPT_12303 = (
    r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe "
    r"-ExecutionPolicy Bypass -NonInteractive -File "
    r"C:\Users\ADMINI~1\AppData\Local\Temp\ps-script-"
    r"5a3f5690-f758-44ba-ba01-c9d6839ab212.ps1"
)


def test_fr12303_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 20648 (marchhare)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12303_cmdline_is_resident_waiter_python():
    assert spw.resident_waiter(MARCHHARE_PS_SCRIPT_12303) is True


def test_fr12303_tray_reaper_declares_resident_waiter_parity():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "12250" in t
    assert "ps-script-" in t


def test_fr12303_sync_recompiles_tray_before_forcenew_when_reaper_cs_in_pull():
    t = SYNC.read_text(encoding="utf-8")
    assert "FR #12303" in t
    idx = t.index("FR #12061")
    block = t[idx : idx + 4200]
    assert "silentprocessreaper" in block.lower()
    assert "Invoke-BobTrayRecompileSilentReaperIfBehindBinary" in block
    assert "FR #12303" in block


def test_fr12303_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12250" in rsr.CLOSE_COMMENT
    assert "FR #12303" in rsr.CLOSE_COMMENT
    assert "FR #12324" in rsr.CLOSE_COMMENT


def test_fr12303_recompile_helper_precedes_forcenew_in_sync_source():
    t = SYNC.read_text(encoding="utf-8")
    needle = "FR #12303: ResidentWaiter lives"
    start = t.index(needle)
    chunk = t[start : start + 2500]
    assert chunk.index("Invoke-BobTrayRecompileSilentReaperIfBehindBinary") < chunk.index("-ForceNew")