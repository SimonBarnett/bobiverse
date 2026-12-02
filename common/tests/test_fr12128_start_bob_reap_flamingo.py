"""FR #12128: Start-Bob silent reap on flamingo (pid 25536) — wait until old bob-tray exits."""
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

# Intake cmdline from SimonBarnett/bobiverse#12128 (pid 25536).
FLAMINGO_START_BOB_12128 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12128_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 25536 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12128_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12128) is True


def test_fr12128_start_bob_presync_settle_waits_for_old_tray_exit():
    t = START.read_text(encoding="utf-8")
    assert "12128" in t
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 1600]
    assert "Wait-BobTraySilentWatchdogForceNewSettle" in block
    assert "-TimeoutSec 190" in block
    assert "FR #12128 pre-sync" in block


def test_fr12128_lifecycle_settle_requires_new_tray_and_zero_old():
    t = LIFE.read_text(encoding="utf-8")
    start = t.index("function Wait-BobTraySilentWatchdogForceNewSettle")
    end = t.index("function Invoke-BobTraySilentWatchdogForceNewIfStale", start)
    block = t[start:end]
    assert "#12128" in block
    assert "oldTrayCount" in block
    assert "old-tray-count=0" in block
    assert "$TimeoutSec = 190" in block
    assert "$TimeoutSec -gt 210" in block
    assert "silent-watchdog heartbeat" in block