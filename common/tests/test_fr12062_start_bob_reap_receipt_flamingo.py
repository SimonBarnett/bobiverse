"""FR #12062: Start-Bob silent reap on flamingo (pid 30820) — class #12057 after merge."""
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

SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"
WORKER = REPO / "bob" / "scripts" / "bob_worker.py"

# Intake cmdline from SimonBarnett/bobiverse#12062 (pid 30820).
FLAMINGO_START_BOB_12062 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12062_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 30820 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12062_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12062) is True


def test_fr12062_sync_considers_start_bob_mtime_for_stale_tray():
    t = SYNC.read_text(encoding="utf-8")
    assert "FR #12062" in t
    idx = t.index("FR #12057")
    block = t[idx : idx + 2200]
    assert "Start-Bob.ps1" in block
    assert "watchdogStampUtc57" in block


def test_fr12062_worker_reloads_silent_watchdog_on_mtime():
    t = WORKER.read_text(encoding="utf-8")
    assert "FR #12062" in t
    assert "def load_silent_process_watchdog" in t
    assert "_SILENT_PROCESS_WATCHDOG_MTIME" in t
    idx = t.index("def _maybe_silent_process_watchdog")
    block = t[idx : idx + 320]
    assert "load_silent_process_watchdog()" in block