"""FR #12061: Start-Bob silent reap on flamingo (pid 31612) — sync must ForceNew after watchdog script pull."""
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

# Intake cmdline from SimonBarnett/bobiverse#12061 (pid 31612).
FLAMINGO_START_BOB_12061 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12061_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 31612 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12061_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12061) is True


def test_fr12061_sync_forcenew_when_silent_watchdog_paths_change_on_pull():
    t = SYNC.read_text(encoding="utf-8")
    assert "FR #12061" in t
    idx = t.index("FR #12061")
    block = t[idx : idx + 3200]
    assert "ORIG_HEAD" in block
    assert "Start-BobFleetTray" in block
    assert "-ForceNew" in block
    assert "silent_process_watchdog" in block or "SilentProcessReaper" in block