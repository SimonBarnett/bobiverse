"""FR #12103: Start-Bob silent reap on flamingo (pid 20296) — inline bob-tray.exe pre-sync ForceNew."""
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

START = REPO / "bob" / "scripts" / "Start-Bob.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12103 (pid 20296).
FLAMINGO_START_BOB_12103 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12103_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 20296 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12103_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12103) is True


def test_fr12103_start_bob_inline_tray_exe_presync_forcenew_before_sync():
    t = START.read_text(encoding="utf-8")
    assert "FR #12103" in t
    idx = t.index("function Invoke-BobStartPreSyncTrayExeForceNewIfStale")
    block = t[idx : idx + 2200]
    assert "bob-tray.exe" in block
    assert "Start-BobFleetTray" in block
    assert "Invoke-BobTraySilentWatchdogForceNewIfStale" in t
    presync_idx = t.index("Invoke-BobStartPreSyncTrayExeForceNewIfStale")
    sync_idx = t.index("sync-from-repo")
    assert idx < presync_idx < sync_idx