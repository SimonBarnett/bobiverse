"""FR #12146: Start-Bob silent reap on flamingo (pid 13616) — pre-sync settle on any tray + NSSM safe-pulse."""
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

# Intake cmdline from SimonBarnett/bobiverse#12146 (pid 13616).
FLAMINGO_START_BOB_12146 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12146_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 13616 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12146_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12146) is True


def test_fr12146_presync_settle_when_tray_present_without_forcenew():
    t = START.read_text(encoding="utf-8")
    assert "12146" in t
    assert "13616" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 2800]
    assert "$trayPresent" in block
    assert "$needSettle" in block
    assert "Wait-BobTraySilentWatchdogForceNewSettle" in block
    assert "Wait-BobStartNssmSilentWatchdogSafePulse" in block
    assert "$needSafePulse" in block
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update


def test_fr12146_lifecycle_nssm_safe_pulse_helper():
    t = LIFE.read_text(encoding="utf-8")
    assert "function Wait-BobStartNssmSilentWatchdogSafePulse" in t
    start = t.index("function Wait-BobStartNssmSilentWatchdogSafePulse")
    end = t.index("function Invoke-BobTraySilentWatchdogForceNewIfStale", start)
    block = t[start:end]
    assert "12146" in block
    assert "13616" in block
    assert "silent-watchdog safe-pulse" in block


def test_fr12146_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12146" in rsr.CLOSE_COMMENT