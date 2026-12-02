"""FR #12072: Start-Bob silent reap on flamingo (pid 24876) — pre-sync tray ForceNew."""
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
LIFE = REPO / "bob" / "tray" / "tools" / "BobTrayLifecycle.ps1"
SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12072 (pid 24876).
FLAMINGO_START_BOB_12072 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12072_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 24876 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12072_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12072) is True


def test_fr12072_start_bob_presync_tray_reload_before_sync():
    t = START.read_text(encoding="utf-8")
    assert "FR #12072" in t
    assert "Invoke-BobStartPreSyncSilentWatchdogTrayReload" in t
    block_start = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[block_start : block_start + 1200]
    assert "Invoke-BobTraySilentWatchdogForceNewIfStale" in block
    assert "sync-from-repo" in t


def test_fr12072_lifecycle_shares_silent_watchdog_pin_forcenew_helper():
    t = LIFE.read_text(encoding="utf-8")
    assert "function Invoke-BobTraySilentWatchdogForceNewIfStale" in t
    fn = "function Invoke-BobTraySilentWatchdogForceNewIfStale"
    start = t.index(fn)
    end = t.index("function Test-BobTrayProcessPresent", start)
    block = t[start:end]
    assert "#12072" in block
    assert "SilentProcessReaper.cs" in block
    assert "Get-BobTrayPriorProcessHits" in t


def test_fr12072_sync_calls_shared_forcenew_helper():
    t = SYNC.read_text(encoding="utf-8")
    assert "Invoke-BobTraySilentWatchdogForceNewIfStale" in t
    assert "sync FR #12069" in t