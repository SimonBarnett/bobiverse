"""FR #12130: Start-Bob silent reap on flamingo (pid 33112) — settle until stale bob-tray exits."""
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

# Intake cmdline from SimonBarnett/bobiverse#12130 (pid 33112).
FLAMINGO_START_BOB_12130 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12130_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 33112 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12130_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12130) is True


def test_fr12130_common_lifecycle_helper_cites_receipt():
    t = COMMON_PS.read_text(encoding="utf-8")
    assert "12130" in t
    assert "33112" in t


def test_fr12130_lifecycle_stale_reaper_helper_and_settle_waits_stale_exit():
    t = LIFE.read_text(encoding="utf-8")
    assert "function Get-BobTrayStaleSilentReaperProcessIds" in t
    assert "12130" in t
    start = t.index("function Wait-BobTraySilentWatchdogForceNewSettle")
    end = t.index("function Invoke-BobTraySilentWatchdogForceNewIfStale", start)
    block = t[start:end]
    assert "Get-BobTrayStaleSilentReaperProcessIds" in block
    assert "$stale.Count -eq 0" in block
    assert "TimeoutSec = 195" in block
    assert "240" in block
    assert "silent-watchdog heartbeat" in block
    assert "Stop-Process -Id $sid -Force" in block


def test_fr12130_start_bob_presync_uses_stale_exit_settle():
    t = START.read_text(encoding="utf-8")
    assert "12130" in t
    assert "33112" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 2800]
    assert "Wait-BobTraySilentWatchdogForceNewSettle" in block
    assert "12146" in block
    # Log tags follow the newest pre-sync FR (FR #12136 extended settle; pins still cite #12130 receipt).
    assert "FR #12136 pre-sync" in block
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update


def test_fr12130_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12130" in rsr.CLOSE_COMMENT