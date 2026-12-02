"""FR #12136: Start-Bob silent reap on flamingo (pid 24520) — pin-stale settle without ForceNew."""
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

# Intake cmdline from SimonBarnett/bobiverse#12136 (pid 24520).
FLAMINGO_START_BOB_12136 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12136_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 24520 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12136_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12136) is True


def test_fr12136_lifecycle_exposes_pin_newest_helper():
    t = LIFE.read_text(encoding="utf-8")
    assert "function Get-BobTraySilentWatchdogPinNewestUtc" in t
    assert "12136" in t
    assert "24520" in t
    fn = t.index("function Invoke-BobTraySilentWatchdogForceNewIfStale")
    block = t[fn : fn + 2000]
    assert "Get-BobTraySilentWatchdogPinNewestUtc" in block


def test_fr12136_start_bob_presync_settles_pin_stale_without_forcenew_only():
    t = START.read_text(encoding="utf-8")
    assert "12136" in t
    assert "24520" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 2800]
    assert "Get-BobTraySilentWatchdogPinNewestUtc" in block
    assert "Get-BobTrayStaleSilentReaperProcessIds" in block
    assert "staleByPin" in block
    assert "pin-stale" in block
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update


def test_fr12136_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12136" in rsr.CLOSE_COMMENT