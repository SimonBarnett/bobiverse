"""FR #12153: Start-Bob silent reap on flamingo (pid 51320) — pin-stale settle + lifecycle ForceNew pins."""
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
COMMON_PS = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
LIFE = REPO / "bob" / "tray" / "tools" / "BobTrayLifecycle.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12153 (pid 51320).
FLAMINGO_START_BOB_12153 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12153_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 51320 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12153_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12153) is True


def test_fr12153_lifecycle_pin_helper_and_force_new_pins_lifecycle():
    t = LIFE.read_text(encoding="utf-8")
    assert "function Get-BobTraySilentWatchdogPinNewestUtc" in t
    assert "12153" in t
    assert "51320" in t
    fn = t.index("function Invoke-BobTraySilentWatchdogForceNewIfStale")
    block = t[fn : fn + 2200]
    assert "Get-BobTraySilentWatchdogPinNewestUtc" in block
    assert "BobTrayLifecycle.ps1" in block
    assert "Bobiverse-Common.ps1" in block


def test_fr12153_common_cites_receipt():
    t = COMMON_PS.read_text(encoding="utf-8")
    assert "12153" in t
    assert "51320" in t


def test_fr12153_start_bob_presync_pin_stale_settle_and_settle_warn():
    t = START.read_text(encoding="utf-8")
    assert "12153" in t
    assert "51320" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 12000]
    assert "Get-BobTraySilentWatchdogPinNewestUtc" in block
    assert "staleByPin" in block
    assert "pin-stale" in block
    assert "settle timed out" in block
    assert "FR #12153 pre-sync" in block
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update


def test_fr12153_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12153" in rsr.CLOSE_COMMENT