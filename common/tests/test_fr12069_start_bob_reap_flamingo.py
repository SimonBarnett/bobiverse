"""FR #12069: Start-Bob silent reap on flamingo (pid 36496) — stale tray vs watchdog pin mtimes."""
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

# Intake cmdline from SimonBarnett/bobiverse#12069 (pid 36496).
FLAMINGO_START_BOB_12069 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12069_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 36496 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12069_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12069) is True


def test_fr12069_sync_force_new_when_live_tray_older_than_watchdog_pins():
    t = SYNC.read_text(encoding="utf-8")
    assert "FR #12069" in t
    idx = t.index("FR #12069")
    block = t[idx : idx + 600]
    assert "Invoke-BobTraySilentWatchdogForceNewIfStale" in block
    life = (REPO / "bob" / "tray" / "tools" / "BobTrayLifecycle.ps1").read_text(encoding="utf-8")
    assert "function Invoke-BobTraySilentWatchdogForceNewIfStale" in life
    assert "Get-BobTrayPriorProcessHits" in life
    assert "Start-BobFleetTray" in life
    assert "-ForceNew" in life
    assert "Test-BobTrayIntentionalExeParkPresent" in life